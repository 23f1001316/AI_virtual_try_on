import os
import io
import uuid
import logging
import cv2
from typing import Union, Tuple, Dict, Any, Optional
import requests
import numpy as np
from PIL import Image
from rembg import remove
from services.garment_segmenter import garment_segmenter

logger = logging.getLogger(__name__)

class GarmentProcessorService:
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(base_dir, "processed_garments")
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def infer_garment_category(self, product_name: Optional[str]) -> str:
        """
        Part 4: Category Keyword Mapping
        Infers exact garment category prompt from product name for Grounding DINO detection.
        Defaults to 'top' or 'upper clothing' if specific category is ambiguous.
        """
        if not product_name or not isinstance(product_name, str):
            return "top"

        name_lower = product_name.lower().strip()

        # Specific garment types (checked first)
        if "one shoulder" in name_lower:
            return "one shoulder top"
        if "crop top" in name_lower:
            return "crop top"
        if "tank top" in name_lower or "camisole" in name_lower or "cami" in name_lower:
            return "tank top"
        if "t-shirt" in name_lower or "tshirt" in name_lower or "tee" in name_lower:
            return "t-shirt"
        if "hoodie" in name_lower or "sweatshirt" in name_lower:
            return "hoodie"
        if "sweater" in name_lower or "pullover" in name_lower or "cardigan" in name_lower or "knit" in name_lower:
            return "sweater"
        if "jacket" in name_lower or "coat" in name_lower or "blazer" in name_lower or "vest" in name_lower:
            return "jacket"
        if "dress" in name_lower or "gown" in name_lower or "frock" in name_lower:
            return "dress"
        if "skirt" in name_lower:
            return "skirt"
        if "pants" in name_lower or "jeans" in name_lower or "trousers" in name_lower or "shorts" in name_lower or "bottom" in name_lower:
            return "pants"
        if "blouse" in name_lower or "shirt" in name_lower or "button-down" in name_lower:
            return "shirt"
        if "top" in name_lower:
            return "top"

        return "upper clothing"

    def detect_model_worn(self, image: Image.Image) -> bool:
        """
        Part 2: Routing Strategy (Standalone vs Model-Worn)
        Analyzes image for human presence using face detection, skin-tone ratio,
        and subject aspect ratio.
        """
        try:
            np_img = np.array(image.convert("RGB"))
            gray = cv2.cvtColor(np_img, cv2.COLOR_RGB2GRAY)

            # 1. OpenCV Haar Cascade Face Detection
            face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))
            if len(faces) > 0:
                return True

            # 2. Skin tone detection in HSV space
            hsv = cv2.cvtColor(np_img, cv2.COLOR_RGB2HSV)
            lower_skin = np.array([0, 20, 70], dtype=np.uint8)
            upper_skin = np.array([25, 170, 255], dtype=np.uint8)
            skin_mask = cv2.inRange(hsv, lower_skin, upper_skin)
            skin_ratio = np.count_nonzero(skin_mask) / (image.width * image.height)

            if skin_ratio > 0.08:
                return True

            # 3. Silhouette Aspect Ratio Check
            alpha = np.array(image.convert("RGBA"))[:, :, 3]
            coords = np.argwhere(alpha > 10)
            if coords.size > 0:
                min_y, min_x = coords.min(axis=0)
                max_y, max_x = coords.max(axis=0)
                h = max_y - min_y
                w = max_x - min_x
                if w > 0 and (h / w) > 1.6:
                    return True

            return False
        except Exception as e:
            logger.warning(f"Model detection check encountered issue, defaulting to standalone: {e}")
            return False

    def download_and_validate_image(self, source: Union[str, Image.Image, bytes]) -> Image.Image:
        """
        Downloads or loads an image from URL, file path, bytes, or PIL Image.
        Validates that it is a valid image.
        """
        if isinstance(source, Image.Image):
            source.verify()
            image = source.copy()
            return image.convert("RGBA")

        if isinstance(source, bytes):
            image = Image.open(io.BytesIO(source))
            image.load()
            return image.convert("RGBA")

        if isinstance(source, str):
            source_str = source.strip()
            if os.path.exists(source_str):
                image = Image.open(source_str)
                image.load()
                return image.convert("RGBA")

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            response = requests.get(source_str, headers=headers, timeout=15)
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "")
            if content_type and not content_type.startswith("image/"):
                logger.warning(f"Header Content-Type '{content_type}' does not explicitly start with image/")

            image_bytes = response.content
            image = Image.open(io.BytesIO(image_bytes))
            image.load()
            return image.convert("RGBA")

        raise ValueError("Unsupported image source type provided.")

    def remove_background(self, image: Image.Image) -> Image.Image:
        """
        Removes background using rembg while preserving RGBA transparency.
        """
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        bg_removed = remove(image)
        if isinstance(bg_removed, Image.Image):
            return bg_removed.convert("RGBA")
        elif isinstance(bg_removed, bytes):
            return Image.open(io.BytesIO(bg_removed)).convert("RGBA")
        else:
            raise ValueError("rembg returned an invalid image response.")

    def crop_garment(self, image: Image.Image, margin_px: int = 15) -> Image.Image:
        """
        Finds the bounding box of non-transparent garment pixels (alpha thresholding)
        and crops excess transparent space while retaining margin_px on all sides.
        Prevents cropping sleeves, collars, or hems.
        """
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        np_img = np.array(image)
        alpha = np_img[:, :, 3]

        non_zero_coords = np.argwhere(alpha > 10)
        if non_zero_coords.size == 0:
            logger.warning("No non-transparent garment pixels found; returning original image.")
            return image

        min_y, min_x = non_zero_coords.min(axis=0)
        max_y, max_x = non_zero_coords.max(axis=0)

        width, height = image.size

        left = max(0, int(min_x) - margin_px)
        top = max(0, int(min_y) - margin_px)
        right = min(width, int(max_x) + 1 + margin_px)
        bottom = min(height, int(max_y) + 1 + margin_px)

        return image.crop((left, top, right, bottom))

    def resize_and_pad(
        self,
        image: Image.Image,
        target_size: Tuple[int, int] = (768, 1024),
        padding_margin: int = 20
    ) -> Image.Image:
        """
        Resizes garment while maintaining aspect ratio (no stretching).
        Centers and pads it onto a transparent target_size canvas (default 768x1024).
        """
        target_w, target_h = target_size
        crop_w, crop_h = image.size

        if crop_w <= 0 or crop_h <= 0:
            raise ValueError("Invalid cropped image dimensions.")

        avail_w = max(1, target_w - (2 * padding_margin))
        avail_h = max(1, target_h - (2 * padding_margin))

        scale = min(avail_w / crop_w, avail_h / crop_h)
        new_w = max(1, int(crop_w * scale))
        new_h = max(1, int(crop_h * scale))

        resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

        paste_x = (target_w - new_w) // 2
        paste_y = (target_h - new_h) // 2

        canvas.paste(resized, (paste_x, paste_y), resized)
        return canvas

    def process_garment(
        self,
        source: Union[str, Image.Image, bytes],
        product_name: Optional[str] = None,
        target_size: Tuple[int, int] = (768, 1024),
        crop_margin: int = 15,
        canvas_margin: int = 20
    ) -> Dict[str, Any]:
        """
        Hybrid Pipeline Execution:
        1. Downloads/Validates image.
        2. Infers garment category prompt.
        3. Routes image:
           - Model-worn -> Grounded SAM 2 (`processing_method: "grounded_sam2"`)
           - Standalone -> rembg (`processing_method: "rembg"`)
        4. Applies fallback with warning if model-worn segmentation fails (`processing_method: "rembg_fallback"`).
        """
        try:
            # 1. Download & Validate
            validated_img = self.download_and_validate_image(source)

            # 2. Category Inference
            garment_category = self.infer_garment_category(product_name)

            # 3. Model-Worn Routing Check
            is_model_worn = self.detect_model_worn(validated_img)

            processing_method = "rembg"
            warning_msg = None

            if is_model_worn:
                logger.info(f"Model-worn subject detected. Routing to Grounded SAM 2 with prompt '{garment_category}'.")
                segment_res = garment_segmenter.process_model_garment(
                    validated_img,
                    category_prompt=garment_category,
                    target_size=target_size,
                    crop_margin=crop_margin,
                    canvas_margin=canvas_margin
                )
                if segment_res.get("success"):
                    segment_res["garment_category"] = garment_category
                    segment_res["processing_method"] = "grounded_sam2"
                    segment_res["warning"] = None
                    return segment_res
                else:
                    logger.warning("Grounded SAM 2 model segmentation unavailable/failed. Falling back to rembg with warning.")
                    processing_method = "rembg"
                    warning_msg = "Model-worn subject detected. Grounded SAM 2 processing failed or was unavailable; fell back to rembg. Model/person subject may remain in output."

            # Standalone or Fallback processing using rembg
            bg_removed_img = self.remove_background(validated_img)
            cropped_garment = self.crop_garment(bg_removed_img, margin_px=crop_margin)
            final_canvas = self.resize_and_pad(
                cropped_garment,
                target_size=target_size,
                padding_margin=canvas_margin
            )

            filename = f"garment_{uuid.uuid4().hex[:12]}.png"
            filepath = os.path.join(self.output_dir, filename)
            final_canvas.save(filepath, format="PNG")

            return {
                "success": True,
                "processed_image_path": os.path.abspath(filepath),
                "filename": filename,
                "relative_path": os.path.join("processed_garments", filename),
                "canvas_size": target_size,
                "processing_method": processing_method,
                "garment_category": garment_category,
                "warning": warning_msg,
                "aspect_ratio_preserved": True
            }

        except Exception as e:
            logger.error(f"Error processing garment: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": f"Garment processing failed: {str(e)}"
            }

    def process_product_url(
        self,
        product_url: str,
        target_size: Tuple[int, int] = (768, 1024),
        crop_margin: int = 15,
        canvas_margin: int = 20
    ) -> Dict[str, Any]:
        """
        Integrated Pipeline Execution:
        1. Calls Phase 2 product extraction (p_extractor.extract_product).
        2. Obtains product_name and product image URL directly.
        3. Passes them to Phase 3 garment processor (process_garment) for category detection & segmentation.
        4. Returns combined metadata including product_name, garment_category, processing_method,
           processed_image_path, and warning if fallback occurred.
        """
        from services.product_extractor import p_extractor

        extraction_result = p_extractor.extract_product(product_url)
        if not extraction_result.get("success"):
            return {
                "success": False,
                "error": extraction_result.get("message") or "Phase 2 product extraction failed."
            }

        product_name = extraction_result.get("name")
        extracted_image_url = extraction_result.get("image")

        if not extracted_image_url:
            return {
                "success": False,
                "error": "Phase 2 extraction succeeded but returned no valid product image URL."
            }

        processing_result = self.process_garment(
            source=extracted_image_url,
            product_name=product_name,
            target_size=target_size,
            crop_margin=crop_margin,
            canvas_margin=canvas_margin
        )

        if not processing_result.get("success"):
            return processing_result

        processing_result["product_name"] = product_name
        processing_result["extracted_image_url"] = extracted_image_url
        processing_result["source"] = extraction_result.get("source")
        return processing_result

garment_processor = GarmentProcessorService()
