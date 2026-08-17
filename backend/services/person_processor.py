import os
import io
import uuid
import logging
from typing import Union, Tuple, Dict, Any, Optional
import numpy as np
from PIL import Image, ImageOps
import torch
import torchvision
from torchvision.models.detection import (
    ssdlite320_mobilenet_v3_large,
    SSDLite320_MobileNet_V3_Large_Weights,
    fasterrcnn_mobilenet_v3_large_fpn,
    FasterRCNN_MobileNet_V3_Large_FPN_Weights
)

logger = logging.getLogger(__name__)

class PersonProcessorService:
    """
    Modular Person Preprocessing Service for AI Virtual Try-On.
    Pipeline: Validate Image -> Auto-Orient -> Detect Person -> Suitability Checks ->
              Safe Margin Crop -> Aspect Ratio Preserving Resize & Pad -> Normalize Output (768x1024).
    """
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(base_dir, "processed_persons")
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.detector_model = None
        self._detector_loaded = False
        self._init_detector()

    def _init_detector(self):
        """
        Loads lightweight COCO person detection model from torchvision.
        COCO class ID for 'person' is 1.
        """
        try:
            logger.info(f"Loading person detector on {self.device}...")
            # Try SSDLite320 MobileNet V3 Large first (fast & lightweight)
            try:
                weights = SSDLite320_MobileNet_V3_Large_Weights.DEFAULT
                self.detector_model = ssdlite320_mobilenet_v3_large(weights=weights).to(self.device)
            except Exception:
                weights = FasterRCNN_MobileNet_V3_Large_FPN_Weights.DEFAULT
                self.detector_model = fasterrcnn_mobilenet_v3_large_fpn(weights=weights).to(self.device)

            self.detector_model.eval()
            self._detector_loaded = True
            logger.info("Person detector model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load torchvision person detector: {e}", exc_info=True)
            self._detector_loaded = False

    def validate_and_orient_image(self, source: Union[str, Image.Image, bytes]) -> Image.Image:
        """
        Validates image format, checks for corruption, applies EXIF auto-rotation,
        and converts to RGB. Supports JPG, JPEG, PNG, WEBP.
        """
        image = None

        if isinstance(source, Image.Image):
            image = source.copy()
        elif isinstance(source, bytes):
            image = Image.open(io.BytesIO(source))
            image.load()
        elif isinstance(source, str):
            source_str = source.strip()
            if os.path.exists(source_str):
                image = Image.open(source_str)
                image.load()
            else:
                import requests
                headers = {"User-Agent": "Mozilla/5.0"}
                resp = requests.get(source_str, headers=headers, timeout=15)
                resp.raise_for_status()
                image = Image.open(io.BytesIO(resp.content))
                image.load()
        else:
            raise ValueError("Unsupported image source type.")

        if image is None:
            raise ValueError("Invalid or unreadable image source.")

        # EXIF Auto-Rotation
        try:
            image = ImageOps.exif_transpose(image)
        except Exception as e:
            logger.debug(f"EXIF transpose skipped: {e}")

        # Format & Dimension check
        if image.width < 10 or image.height < 10:
            raise ValueError("Image dimensions are too small or invalid.")

        return image.convert("RGB")

    def detect_person(
        self,
        image: Image.Image,
        score_threshold: float = 0.45
    ) -> Tuple[int, Optional[list], Optional[str]]:
        """
        Detects person instances in the image.
        COCO class index 1 = 'person'.
        Returns (persons_count, best_box, error_message).
        """
        if not self._detector_loaded or self.detector_model is None:
            return 0, None, "Person detector model is unavailable."

        try:
            # Convert PIL image to Tensor [C, H, W] normalized to [0, 1]
            transform = torchvision.transforms.ToTensor()
            img_tensor = transform(image).to(self.device)

            with torch.no_grad():
                predictions = self.detector_model([img_tensor])[0]

            boxes = predictions["boxes"].cpu().numpy()
            labels = predictions["labels"].cpu().numpy()
            scores = predictions["scores"].cpu().numpy()

            # Filter for class 1 ('person') with score >= score_threshold
            person_boxes = []
            person_scores = []

            w, h = image.size
            img_area = w * h

            for box, label, score in zip(boxes, labels, scores):
                if label == 1 and score >= score_threshold:
                    bw = max(0, box[2] - box[0])
                    bh = max(0, box[3] - box[1])
                    area = bw * bh
                    # Exclude tiny false positive boxes (< 1% of image area)
                    if area >= (0.01 * img_area):
                        person_boxes.append(box.tolist())
                        person_scores.append(float(score))

            persons_count = len(person_boxes)

            if persons_count == 0:
                return 0, None, "No person detected. Please upload a clear photo."

            if persons_count > 1:
                return persons_count, None, "Multiple people detected. Please upload a photo containing only one person."

            # Single person detected
            best_box = person_boxes[0]
            return 1, best_box, None

        except Exception as e:
            logger.error(f"Error during person detection: {e}", exc_info=True)
            return 0, None, f"Person detection failed: {str(e)}"

    def check_photo_suitability(self, image: Image.Image, box: list) -> Optional[str]:
        """
        Basic Photo Suitability Checks:
        - Image size >= 200x200
        - Person bounding box is not extremely small within image (>= 12% of image area)
        """
        w, h = image.size
        if w < 200 or h < 200:
            return "Image resolution is too low. Please upload a higher resolution photo."

        bw = max(0, box[2] - box[0])
        bh = max(0, box[3] - box[1])
        person_area = bw * bh
        img_area = w * h

        if (person_area / img_area) < 0.12:
            return "The person is too small in the frame. Please upload a closer, clearer photo."

        return None

    def crop_person_with_margin(
        self,
        image: Image.Image,
        box: list,
        margin_ratio: float = 0.18
    ) -> Image.Image:
        """
        Crops person using bounding box with safe margin.
        Preserves head, shoulders, torso, arms, and waist.
        """
        w, h = image.size
        xmin, ymin, xmax, ymax = box

        pw = xmax - xmin
        ph = ymax - ymin

        top_margin = max(int(ph * 0.22), 25) # Preserve head space
        bottom_margin = max(int(ph * 0.15), 20) # Preserve waist / hips
        side_margin = max(int(pw * 0.20), 25) # Preserve arms & shoulders

        left = max(0, int(xmin - side_margin))
        top = max(0, int(ymin - top_margin))
        right = min(w, int(xmax + side_margin))
        bottom = min(h, int(ymax + bottom_margin))

        return image.crop((left, top, right, bottom))

    def resize_and_pad_person(
        self,
        crop_img: Image.Image,
        target_size: Tuple[int, int] = (768, 1024),
        padding_margin: int = 20,
        background_color: Tuple[int, int, int] = (245, 245, 247)
    ) -> Image.Image:
        """
        Resizes cropped person image while preserving aspect ratio.
        Centers and pads remaining canvas area onto standardized target_size (default 768x1024).
        """
        target_w, target_h = target_size
        crop_w, crop_h = crop_img.size

        if crop_w <= 0 or crop_h <= 0:
            raise ValueError("Invalid cropped image dimensions.")

        avail_w = max(1, target_w - (2 * padding_margin))
        avail_h = max(1, target_h - (2 * padding_margin))

        scale = min(avail_w / crop_w, avail_h / crop_h)
        new_w = max(1, int(crop_w * scale))
        new_h = max(1, int(crop_h * scale))

        resized = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGB", (target_w, target_h), background_color)

        paste_x = (target_w - new_w) // 2
        paste_y = (target_h - new_h) // 2

        canvas.paste(resized, (paste_x, paste_y))
        return canvas

    def process_person(
        self,
        source: Union[str, Image.Image, bytes],
        target_size: Tuple[int, int] = (768, 1024)
    ) -> Dict[str, Any]:
        """
        Complete Person Preprocessing Pipeline:
        1. Validate & Auto-Orient Image
        2. Detect Person & Check Count (must be exactly 1)
        3. Suitability Checks
        4. Safe Margin Crop
        5. Aspect Ratio Preserving Resize & Pad (768x1024)
        6. Export Normalized Image to processed_persons/person_<uuid>.png
        """
        try:
            # 1. Validate & Orient
            validated_img = self.validate_and_orient_image(source)

            # 2. Person Detection
            count, box, detect_error = self.detect_person(validated_img)
            if detect_error or count != 1 or box is None:
                return {
                    "success": False,
                    "error": detect_error or "Invalid person detection result.",
                    "persons_detected": count
                }

            # 3. Suitability Checks
            suitability_error = self.check_photo_suitability(validated_img, box)
            if suitability_error:
                return {
                    "success": False,
                    "error": suitability_error,
                    "persons_detected": count
                }

            # 4. Crop Person with Safe Margins
            cropped_person = self.crop_person_with_margin(validated_img, box)

            # 5. Resize & Pad onto 768x1024 Canvas
            final_canvas = self.resize_and_pad_person(cropped_person, target_size=target_size)

            # 6. Save Processed Person Image
            filename = f"person_{uuid.uuid4().hex[:12]}.png"
            filepath = os.path.join(self.output_dir, filename)
            final_canvas.save(filepath, format="PNG")

            return {
                "success": True,
                "processed_image_path": os.path.abspath(filepath),
                "filename": filename,
                "relative_path": os.path.join("processed_persons", filename),
                "width": target_size[0],
                "height": target_size[1],
                "persons_detected": count
            }

        except Exception as e:
            logger.error(f"Error in person preprocessing pipeline: {e}", exc_info=True)
            return {
                "success": False,
                "error": f"Person preprocessing failed: {str(e)}",
                "persons_detected": 0
            }

person_processor = PersonProcessorService()
