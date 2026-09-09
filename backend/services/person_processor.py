import os
import io
import uuid
import logging
import threading
from typing import Union, Tuple, Dict, Any, Optional

import numpy as np
from PIL import Image, ImageOps

import torch
import torchvision

from torchvision.models.detection import (
    ssdlite320_mobilenet_v3_large,
    SSDLite320_MobileNet_V3_Large_Weights,
    fasterrcnn_mobilenet_v3_large_fpn,
    FasterRCNN_MobileNet_V3_Large_FPN_Weights,
)


logger = logging.getLogger(__name__)


class PersonProcessorService:
    """
    Modular Person Preprocessing Service for AI Virtual Try-On.

    Pipeline:

        Validate Image
              ↓
        Auto-Orient
              ↓
        Detect Person
              ↓
        Suitability Checks
              ↓
        Safe Margin Crop
              ↓
        Aspect Ratio Preserving Resize + Pad
              ↓
        Normalized 768x1024 Image
    """

    # ============================================================
    # INITIALIZATION
    # ============================================================

    def __init__(
        self,
        output_dir: Optional[str] = None,
        detection_threshold: float = 0.45,
        target_size: Tuple[int, int] = (768, 1024),
    ):

        if output_dir is None:

            base_dir = os.path.dirname(
                os.path.dirname(
                    os.path.abspath(__file__)
                )
            )

            output_dir = os.path.join(
                base_dir,
                "processed_persons",
            )

        self.output_dir = output_dir

        os.makedirs(
            self.output_dir,
            exist_ok=True,
        )

        # --------------------------------------------------------
        # Configuration
        # --------------------------------------------------------

        self.device = (
            "cuda"
            if torch.cuda.is_available()
            else "cpu"
        )

        self.detection_threshold = detection_threshold
        self.target_size = target_size

        # --------------------------------------------------------
        # Detector
        # --------------------------------------------------------

        self.detector_model = None
        self._detector_loaded = False

        # Reusable transform.
        # Original code created ToTensor() for every detection.
        self.transform = torchvision.transforms.ToTensor()

        # Protect shared model during concurrent requests.
        self._detector_lock = threading.Lock()

        self._init_detector()

    # ============================================================
    # DETECTOR INITIALIZATION
    # ============================================================

    def _init_detector(self):
        """
        Load lightweight COCO person detector.

        Preferred:
            SSDLite320 MobileNet V3 Large

        Fallback:
            Faster R-CNN MobileNet V3 Large FPN

        COCO class ID:
            1 = person
        """

        try:

            logger.info(
                "Loading person detector on %s...",
                self.device,
            )

            # ----------------------------------------------------
            # First choice: lightweight SSDLite
            # ----------------------------------------------------

            try:

                weights = (
                    SSDLite320_MobileNet_V3_Large_Weights.DEFAULT
                )

                self.detector_model = (
                    ssdlite320_mobilenet_v3_large(
                        weights=weights
                    )
                    .to(self.device)
                )

                logger.info(
                    "Using SSDLite320 MobileNet V3 Large."
                )

            # ----------------------------------------------------
            # Fallback: Faster R-CNN
            # ----------------------------------------------------

            except Exception as e:

                logger.warning(
                    "SSDLite initialization failed: %s. "
                    "Falling back to Faster R-CNN.",
                    e,
                )

                weights = (
                    FasterRCNN_MobileNet_V3_Large_FPN_Weights.DEFAULT
                )

                self.detector_model = (
                    fasterrcnn_mobilenet_v3_large_fpn(
                        weights=weights
                    )
                    .to(self.device)
                )

                logger.info(
                    "Using Faster R-CNN MobileNet V3 Large FPN."
                )

            # ----------------------------------------------------
            # Evaluation mode
            # ----------------------------------------------------

            self.detector_model.eval()

            self._detector_loaded = True

            logger.info(
                "Person detector loaded successfully."
            )

        except Exception as e:

            logger.error(
                "Failed to load person detector: %s",
                e,
                exc_info=True,
            )

            self.detector_model = None
            self._detector_loaded = False

    # ============================================================
    # IMAGE VALIDATION
    # ============================================================

    def validate_and_orient_image(
        self,
        source: Union[str, Image.Image, bytes],
    ) -> Image.Image:
        """
        Validate image, load it, apply EXIF orientation and
        convert it to RGB.

        Supported:
            JPG
            JPEG
            PNG
            WEBP
        """

        image = None

        # --------------------------------------------------------
        # PIL image
        # --------------------------------------------------------

        if isinstance(source, Image.Image):

            image = source.copy()

        # --------------------------------------------------------
        # Raw bytes
        # --------------------------------------------------------

        elif isinstance(source, bytes):

            with Image.open(
                io.BytesIO(source)
            ) as img:

                img.load()
                image = img.copy()

        # --------------------------------------------------------
        # File path / URL
        # --------------------------------------------------------

        elif isinstance(source, str):

            source_str = source.strip()

            if not source_str:

                raise ValueError(
                    "Image source cannot be empty."
                )

            # ----------------------------------------------------
            # Local file
            # ----------------------------------------------------

            if os.path.isfile(source_str):

                with Image.open(
                    source_str
                ) as img:

                    img.load()
                    image = img.copy()

            # ----------------------------------------------------
            # Remote URL
            # ----------------------------------------------------

            else:

                import requests

                headers = {
                    "User-Agent": "Mozilla/5.0"
                }

                response = requests.get(
                    source_str,
                    headers=headers,
                    timeout=15,
                )

                response.raise_for_status()

                # Basic response-size protection.
                max_size = 20 * 1024 * 1024

                if len(response.content) > max_size:

                    raise ValueError(
                        "Remote image is too large."
                    )

                with Image.open(
                    io.BytesIO(response.content)
                ) as img:

                    img.load()
                    image = img.copy()

        else:

            raise ValueError(
                "Unsupported image source type."
            )

        if image is None:

            raise ValueError(
                "Invalid or unreadable image source."
            )

        # --------------------------------------------------------
        # EXIF orientation
        # --------------------------------------------------------

        try:

            image = ImageOps.exif_transpose(
                image
            )

        except Exception as e:

            logger.debug(
                "EXIF transpose skipped: %s",
                e,
            )

        # --------------------------------------------------------
        # Dimension validation
        # --------------------------------------------------------

        if (
            image.width < 10
            or image.height < 10
        ):

            raise ValueError(
                "Image dimensions are too small or invalid."
            )

        return image.convert("RGB")

    # ============================================================
    # PERSON DETECTION
    # ============================================================

    def detect_person(
        self,
        image: Image.Image,
        score_threshold: Optional[float] = None,
    ) -> Tuple[int, Optional[list], Optional[str]]:
        """
        Detect people in an image.

        Returns:

            (
                persons_count,
                best_box,
                error_message
            )

        COCO:
            class 1 = person
        """

        if (
            not self._detector_loaded
            or self.detector_model is None
        ):

            return (
                0,
                None,
                "Person detector model is unavailable.",
            )

        threshold = (
            score_threshold
            if score_threshold is not None
            else self.detection_threshold
        )

        try:

            # ----------------------------------------------------
            # Convert image → tensor
            # ----------------------------------------------------

            img_tensor = self.transform(
                image
            ).to(self.device)

            # ----------------------------------------------------
            # Inference
            #
            # inference_mode() is optimized for inference
            # and avoids autograd bookkeeping.
            # ----------------------------------------------------

            with self._detector_lock:

                with torch.inference_mode():

                    predictions = (
                        self.detector_model(
                            [img_tensor]
                        )[0]
                    )

            boxes = (
                predictions["boxes"]
                .detach()
                .cpu()
                .numpy()
            )

            labels = (
                predictions["labels"]
                .detach()
                .cpu()
                .numpy()
            )

            scores = (
                predictions["scores"]
                .detach()
                .cpu()
                .numpy()
            )

            # ----------------------------------------------------
            # Person filtering
            # ----------------------------------------------------

            person_boxes = []
            person_scores = []

            w, h = image.size
            image_area = w * h

            for box, label, score in zip(
                boxes,
                labels,
                scores,
            ):

                if (
                    label == 1
                    and score >= threshold
                ):

                    bw = max(
                        0,
                        box[2] - box[0]
                    )

                    bh = max(
                        0,
                        box[3] - box[1]
                    )

                    area = bw * bh

                    # Ignore tiny detections.
                    if area >= (
                        0.01 * image_area
                    ):

                        person_boxes.append(
                            box.tolist()
                        )

                        person_scores.append(
                            float(score)
                        )

            persons_count = len(
                person_boxes
            )

            # ----------------------------------------------------
            # No person
            # ----------------------------------------------------

            if persons_count == 0:

                return (
                    0,
                    None,
                    "No person detected. "
                    "Please upload a clear photo.",
                )

            # ----------------------------------------------------
            # Multiple people
            # ----------------------------------------------------

            if persons_count > 1:

                return (
                    persons_count,
                    None,
                    "Multiple people detected. "
                    "Please upload a photo "
                    "containing only one person.",
                )

            # ----------------------------------------------------
            # Single person
            # ----------------------------------------------------

            return (
                1,
                person_boxes[0],
                None,
            )

        except Exception as e:

            logger.error(
                "Error during person detection: %s",
                e,
                exc_info=True,
            )

            return (
                0,
                None,
                f"Person detection failed: {str(e)}",
            )

    # ============================================================
    # PHOTO SUITABILITY
    # ============================================================

    def check_photo_suitability(
        self,
        image: Image.Image,
        box: list,
    ) -> Optional[str]:
        """
        Basic suitability checks.
        """

        w, h = image.size

        if w < 200 or h < 200:

            return (
                "Image resolution is too low. "
                "Please upload a higher resolution photo."
            )

        bw = max(
            0,
            box[2] - box[0]
        )

        bh = max(
            0,
            box[3] - box[1]
        )

        person_area = bw * bh
        image_area = w * h

        if image_area <= 0:

            return "Invalid image dimensions."

        if (
            person_area / image_area
        ) < 0.12:

            return (
                "The person is too small in the frame. "
                "Please upload a closer, clearer photo."
            )

        return None

    # ============================================================
    # PERSON CROPPING
    # ============================================================

    def crop_person_with_margin(
        self,
        image: Image.Image,
        box: Optional[list] = None,
        margin_ratio: float = 0.18,
        category: str = "top",
    ) -> Image.Image:
        """
        Crop person with safe margins.

        Dress:
            Larger bottom margin.

        Top:
            Smaller bottom margin.
        """

        w, h = image.size

        if (
            not box
            or len(box) < 4
        ):

            logger.info(
                "Bounding box unavailable. "
                "Using full image fallback."
            )

            box = [
                0,
                0,
                w,
                h,
            ]

        xmin, ymin, xmax, ymax = box

        # Clamp coordinates to image boundaries.
        xmin = max(0, min(w, int(xmin)))
        ymin = max(0, min(h, int(ymin)))
        xmax = max(0, min(w, int(xmax)))
        ymax = max(0, min(h, int(ymax)))

        pw = max(
            1,
            xmax - xmin
        )

        ph = max(
            1,
            ymax - ymin
        )

        top_margin = max(
            int(ph * 0.22),
            25,
        )

        side_margin = max(
            int(pw * 0.20),
            25,
        )

        category_clean = (
            category or ""
        ).strip().lower()

        # --------------------------------------------------------
        # Dress
        # --------------------------------------------------------

        if category_clean in [
            "dress",
            "frock",
            "gown",
            "overall",
            "one-piece",
        ]:

            bottom_margin = max(
                int(ph * 0.45),
                h - int(ymax),
            )

        # --------------------------------------------------------
        # Top
        # --------------------------------------------------------

        else:

            bottom_margin = max(
                int(ph * 0.15),
                20,
            )

        left = max(
            0,
            int(xmin - side_margin)
        )

        top = max(
            0,
            int(ymin - top_margin)
        )

        right = min(
            w,
            int(xmax + side_margin)
        )

        bottom = min(
            h,
            int(ymax + bottom_margin)
        )

        if (
            right <= left
            or bottom <= top
        ):

            logger.info(
                "Invalid crop dimensions. "
                "Using full image."
            )

            return image.copy()

        return image.crop(
            (
                left,
                top,
                right,
                bottom,
            )
        )

    # ============================================================
    # RESIZE + PAD
    # ============================================================

    def resize_and_pad_person(
        self,
        crop_img: Image.Image,
        target_size: Optional[Tuple[int, int]] = None,
        padding_margin: int = 20,
        background_color: Tuple[int, int, int] = (
            245,
            245,
            247,
        ),
    ) -> Image.Image:
        """
        Resize cropped person while preserving aspect ratio.

        Default output:
            768 x 1024
        """

        if target_size is None:
            target_size = self.target_size

        target_w, target_h = target_size

        crop_w, crop_h = crop_img.size

        if (
            crop_w <= 0
            or crop_h <= 0
        ):

            raise ValueError(
                "Invalid cropped image dimensions."
            )

        avail_w = max(
            1,
            target_w - (
                2 * padding_margin
            ),
        )

        avail_h = max(
            1,
            target_h - (
                2 * padding_margin
            ),
        )

        scale = min(
            avail_w / crop_w,
            avail_h / crop_h,
        )

        new_w = max(
            1,
            int(crop_w * scale),
        )

        new_h = max(
            1,
            int(crop_h * scale),
        )

        resized = crop_img.resize(
            (
                new_w,
                new_h,
            ),
            Image.Resampling.LANCZOS,
        )

        canvas = Image.new(
            "RGB",
            (
                target_w,
                target_h,
            ),
            background_color,
        )

        paste_x = (
            target_w - new_w
        ) // 2

        paste_y = (
            target_h - new_h
        ) // 2

        canvas.paste(
            resized,
            (
                paste_x,
                paste_y,
            ),
        )

        return canvas

    # ============================================================
    # MAIN PROCESSOR
    # ============================================================

    def process_person(
        self,
        source: Union[
            str,
            Image.Image,
            bytes,
        ],
        target_size: Optional[
            Tuple[int, int]
        ] = None,
        category: str = "top",
    ) -> Dict[str, Any]:
        """
        Complete preprocessing pipeline.
        """

        try:

            total_start = (
                __import__("time")
                .perf_counter()
            )

            if target_size is None:
                target_size = self.target_size

            # ----------------------------------------------------
            # 1. Validate + orient
            # ----------------------------------------------------

            validated_img = (
                self.validate_and_orient_image(
                    source
                )
            )

            # ----------------------------------------------------
            # 2. Detect person
            # ----------------------------------------------------

            count, box, detect_error = (
                self.detect_person(
                    validated_img
                )
            )

            if (
                detect_error
                or count != 1
                or box is None
            ):

                return {
                    "success": False,
                    "error": (
                        detect_error
                        or "Invalid person detection result."
                    ),
                    "persons_detected": count,
                }

            # ----------------------------------------------------
            # 3. Suitability
            # ----------------------------------------------------

            suitability_error = (
                self.check_photo_suitability(
                    validated_img,
                    box,
                )
            )

            if suitability_error:

                return {
                    "success": False,
                    "error": suitability_error,
                    "persons_detected": count,
                }

            # ----------------------------------------------------
            # 4. Crop
            # ----------------------------------------------------

            cropped_person = (
                self.crop_person_with_margin(
                    validated_img,
                    box,
                    category=category,
                )
            )

            # ----------------------------------------------------
            # 5. Resize + pad
            # ----------------------------------------------------

            final_canvas = (
                self.resize_and_pad_person(
                    cropped_person,
                    target_size=target_size,
                )
            )

            # ----------------------------------------------------
            # 6. Save
            # ----------------------------------------------------

            filename = (
                f"person_"
                f"{uuid.uuid4().hex[:12]}"
                f".png"
            )

            filepath = os.path.join(
                self.output_dir,
                filename,
            )

            final_canvas.save(
                filepath,
                format="PNG",
            )

            total_elapsed = (
                __import__("time")
                .perf_counter()
                - total_start
            )

            logger.info(
                "Person preprocessing completed "
                "in %.2f seconds.",
                total_elapsed,
            )

            return {
                "success": True,
                "processed_image_path": (
                    os.path.abspath(filepath)
                ),
                "filename": filename,
                "relative_path": os.path.join(
                    "processed_persons",
                    filename,
                ),
                "width": target_size[0],
                "height": target_size[1],
                "persons_detected": count,
                "latency_seconds": round(
                    total_elapsed,
                    2,
                ),
            }

        except Exception as e:

            logger.error(
                "Error in person preprocessing pipeline: %s",
                e,
                exc_info=True,
            )

            return {
                "success": False,
                "error": (
                    f"Person preprocessing failed: "
                    f"{str(e)}"
                ),
                "persons_detected": 0,
            }


# ================================================================
# GLOBAL SERVICE INSTANCE
# ================================================================

person_processor = PersonProcessorService()