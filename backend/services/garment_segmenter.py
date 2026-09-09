import os
import io
import uuid
import logging
from typing import Union, Tuple, Dict, Any, Optional
import numpy as np
from PIL import Image
import torch

logger = logging.getLogger(__name__)

class GarmentSegmenterService:
    """
    Modular Garment Segmentation Service using Grounding DINO + SAM 2 (or Grounded SAM 2).
    Accurately isolates clothing items from images using prompt-guided zero-shot detection
    and neural segmentation.
    """
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(base_dir, "processed_garments")
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.gd_model = None
        self.gd_processor = None
        self.sam2_model = None
        self.sam2_processor = None
        self._gd_loaded = False
        self._sam2_loaded = False
        
        self._init_models()

    def _init_models(self):
        """
        Loads Grounding DINO and SAM 2 model pipelines from Hugging Face transformers.
        Gracefully handles loading state and logs errors/device status.
        """
        # Grounding DINO Initialization
        try:
            from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
            gd_model_id = "IDEA-Research/grounding-dino-tiny"
            logger.info(f"Loading Grounding DINO from {gd_model_id} on {self.device}...")
            self.gd_processor = AutoProcessor.from_pretrained(gd_model_id)
            self.gd_model = AutoModelForZeroShotObjectDetection.from_pretrained(gd_model_id).to(self.device)
            self._gd_loaded = True
            logger.info("Grounding DINO loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load Grounding DINO: {e}")
            self._gd_loaded = False

        # SAM 2 Initialization
        try:
            from transformers import Sam2Model, Sam2Processor
            sam2_model_id = "facebook/sam2-hiera-tiny"
            logger.info(f"Loading SAM 2 from {sam2_model_id} on {self.device}...")
            self.sam2_processor = Sam2Processor.from_pretrained(sam2_model_id)
            self.sam2_model = Sam2Model.from_pretrained(sam2_model_id).to(self.device)
            self._sam2_loaded = True
            logger.info("SAM 2 loaded successfully.")
        except Exception as e:
            # Fallback to SAM 1 if SAM 2 variant unavailable
            try:
                from transformers import SamModel, SamProcessor
                sam_model_id = "facebook/sam-vit-base"
                logger.info(f"Attempting SAM fallback from {sam_model_id} on {self.device}...")
                self.sam2_processor = SamProcessor.from_pretrained(sam_model_id)
                self.sam2_model = SamModel.from_pretrained(sam_model_id).to(self.device)
                self._sam2_loaded = True
                logger.info("SAM fallback loaded successfully.")
            except Exception as e2:
                logger.error(f"Failed to load SAM 2 and SAM fallback: SAM2 error: {e} | SAM1 error: {e2}")
                self._sam2_loaded = False

    def is_available(self) -> bool:
        """Returns True if both Grounding DINO and SAM 2 models are loaded."""
        return self._gd_loaded and self._sam2_loaded

    def get_load_status(self) -> Dict[str, Any]:
        """Returns detailed load status of models and device."""
        return {
            "grounding_dino_loaded": self._gd_loaded,
            "sam2_loaded": self._sam2_loaded,
            "device": self.device,
            "is_available": self.is_available()
        }

    def detect_garment_with_confidence(
        self,
        image: Image.Image,
        category_prompt: str = "top",
        box_threshold: float = 0.20,
        text_threshold: float = 0.20
    ) -> Tuple[Optional[list], Optional[float]]:
        """
        Uses Grounding DINO to detect the requested garment in the image.
        Returns (best_box, confidence_score) where best_box is [xmin, ymin, xmax, ymax].
        Rejects unreasonable boxes (e.g. box covering > 92% of full image or area < 100 px).
        """
        if not self._gd_loaded:
            logger.warning("Grounding DINO model not loaded.")
            return None, None

        try:
            prompt_text = category_prompt.strip().rstrip(".") + "."
            rgb_img = image.convert("RGB")
            w, h = rgb_img.size
            img_area = w * h

            inputs = self.gd_processor(images=rgb_img, text=prompt_text, return_tensors="pt").to(self.device)
            with torch.no_grad():
                outputs = self.gd_model(**inputs)

            target_sizes = [(h, w)] # (height, width)
            if hasattr(self.gd_processor, "post_process_grounded_object_detection"):
                results = self.gd_processor.post_process_grounded_object_detection(
                    outputs=outputs,
                    input_ids=inputs.input_ids,
                    threshold=box_threshold,
                    text_threshold=text_threshold,
                    target_sizes=target_sizes
                )[0]
            elif hasattr(self.gd_processor, "post_process_grounding_object_detection"):
                results = self.gd_processor.post_process_grounding_object_detection(
                    outputs=outputs,
                    input_ids=inputs.input_ids,
                    threshold=box_threshold,
                    text_threshold=text_threshold,
                    target_sizes=target_sizes
                )[0]
            else:
                results = self.gd_processor.image_processor.post_process_object_detection(
                    outputs=outputs,
                    threshold=box_threshold,
                    target_sizes=target_sizes
                )[0]

            boxes = results.get("boxes", [])
            scores = results.get("scores", [])

            if len(boxes) > 0:
                # Filter boxes: discard boxes covering > 92% of entire image or area < 100
                valid_candidates = []
                for box_tensor, score_tensor in zip(boxes, scores):
                    box_list = box_tensor.cpu().numpy().tolist() # [xmin, ymin, xmax, ymax]
                    score_val = float(score_tensor.cpu().item())
                    bw = max(0, box_list[2] - box_list[0])
                    bh = max(0, box_list[3] - box_list[1])
                    box_area = bw * bh
                    if box_area >= 100 and box_area <= (0.92 * img_area):
                        valid_candidates.append((box_list, score_val))

                if valid_candidates:
                    # Select candidate with highest confidence score
                    valid_candidates.sort(key=lambda x: x[1], reverse=True)
                    best_box, best_score = valid_candidates[0]
                    return best_box, best_score

            return None, None
        except Exception as e:
            logger.error(f"Error in Grounding DINO detection: {e}", exc_info=True)
            return None, None

    def detect_bounding_box(
        self,
        image: Image.Image,
        category_prompt: str = "top",
        box_threshold: float = 0.20,
        text_threshold: float = 0.20
    ) -> Optional[list]:
        """
        Uses Grounding DINO to get bounding box for target prompt in image.
        Returns box in [xmin, ymin, xmax, ymax] format.
        """
        box, _ = self.detect_garment_with_confidence(
            image=image,
            category_prompt=category_prompt,
            box_threshold=box_threshold,
            text_threshold=text_threshold
        )
        return box

    def generate_sam2_raw_mask(self, rgb_img: Image.Image, box: list) -> Optional[np.ndarray]:
        """
        Passes bounding box to SAM 2 / SAM 1 model.
        Selects the best candidate mask based on predicted IoU scores if available.
        Scales the raw SAM mask directly to original image dimensions (w, h).
        """
        if not self._sam2_loaded or box is None:
            return None

        w, h = rgb_img.size
        try:
            import cv2
            input_boxes = [[box]] # [[[xmin, ymin, xmax, ymax]]]
            inputs = self.sam2_processor(images=rgb_img, input_boxes=input_boxes, return_tensors="pt").to(self.device)
            with torch.no_grad():
                outputs = self.sam2_model(**inputs)

            pred_masks = outputs.pred_masks.squeeze().cpu().numpy() # (num_masks, H, W) or (H, W)
            
            iou_scores = None
            for attr in ["iou_scores", "iou_predictions", "pred_iou_scores"]:
                if hasattr(outputs, attr) and getattr(outputs, attr) is not None:
                    iou_scores = getattr(outputs, attr).squeeze().cpu().numpy()
                    break

            best_mask = None
            if pred_masks.ndim == 3: # Multiple candidate masks returned by SAM
                if iou_scores is not None and iou_scores.ndim == 1 and len(iou_scores) == pred_masks.shape[0]:
                    best_idx = int(np.argmax(iou_scores))
                    best_mask = pred_masks[best_idx]
                else:
                    best_mask = pred_masks[0]
            elif pred_masks.ndim == 2:
                best_mask = pred_masks
            else:
                best_mask = pred_masks[0] if pred_masks.size > 0 else None

            if best_mask is None:
                return None

            # Convert to binary probabilities
            binary_raw = (best_mask > 0.5).astype(np.uint8) * 255
            
            # Resize SAM mask directly to original image dimensions (w, h)
            if binary_raw.shape[:2] != (h, w):
                binary_raw = cv2.resize(binary_raw, (w, h), interpolation=cv2.INTER_LINEAR)
                _, binary_raw = cv2.threshold(binary_raw, 127, 255, cv2.THRESH_BINARY)

            return binary_raw

        except Exception as e:
            logger.error(f"Error in SAM 2 raw mask generation: {e}", exc_info=True)
            return None

    def refine_mask(self, raw_binary_mask: np.ndarray, h: int, w: int) -> np.ndarray:
        """
        High-fidelity, non-destructive mask refinement:
        1. Small 3x3 morphological opening to remove tiny isolated noise pixels.
        2. Small 5x5 morphological closing to bridge micro-gaps.
        3. NO contour filling or solid painting (preserves necklines, shoulders, cutouts, arms).
        4. Light 3x3 edge feathering for smooth transparent alpha export.
        """
        import cv2

        if raw_binary_mask.shape[:2] != (h, w):
            binary = cv2.resize(raw_binary_mask.astype(np.uint8), (w, h), interpolation=cv2.INTER_LINEAR)
        else:
            binary = raw_binary_mask.astype(np.uint8)

        if binary.max() <= 1:
            binary = (binary * 255).astype(np.uint8)

        _, binary = cv2.threshold(binary, 127, 255, cv2.THRESH_BINARY)

        # 1. Small 3x3 kernel for noise removal (opening)
        kernel_3x3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        clean = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel_3x3)

        # 2. Small 5x5 kernel for micro-gap closing
        kernel_5x5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, kernel_5x5)

        # 3. Light edge feathering (3x3 Gaussian blur) for smooth transparent PNG export
        feathered = cv2.GaussianBlur(clean.astype(np.float32), (3, 3), 0.8)
        refined_mask = np.clip(feathered, 0, 255).astype(np.uint8)

        return refined_mask

    def validate_and_constrain_mask(
        self,
        mask: np.ndarray,
        box: Optional[list],
        h: int,
        w: int
    ) -> Optional[np.ndarray]:
        """
        Validates the mask and trims mask pixels that extend far outside the Grounding DINO box:
        - Must not be empty (> 200 non-zero px)
        - Must not cover most of full image (< 75% coverage)
        - Must overlap substantially with detected box
        - Removes mask pixels extending far outside the detection box (allows padding margin around box)
        Returns constrained refined mask or None if invalid.
        """
        if mask is None or np.count_nonzero(mask > 50) < 200:
            logger.warning("Sanity check failed: Mask is empty or has fewer than 200 pixels.")
            return None

        img_area = w * h
        mask_nonzero = np.count_nonzero(mask > 50)
        if mask_nonzero > (0.75 * img_area):
            logger.warning("Sanity check failed: Mask covers > 75% of entire image.")
            return None

        constrained_mask = mask.copy()

        if box is not None:
            xmin, ymin, xmax, ymax = [int(v) for v in box]
            box_w = max(1, xmax - xmin)
            box_h = max(1, ymax - ymin)

            # Allow a small padding margin around the box (15% of box dimension or min 25px)
            pad_x = max(25, int(box_w * 0.15))
            pad_y = max(25, int(box_h * 0.15))

            allowed_xmin = max(0, xmin - pad_x)
            allowed_ymin = max(0, ymin - pad_y)
            allowed_xmax = min(w, xmax + pad_x)
            allowed_ymax = min(h, ymax + pad_y)

            # Create spatial box constraint mask
            spatial_mask = np.zeros((h, w), dtype=np.uint8)
            spatial_mask[allowed_ymin:allowed_ymax, allowed_xmin:allowed_xmax] = 255

            # Trim pixels outside allowed bounding region
            constrained_mask = np.minimum(constrained_mask, spatial_mask)

            # Check overlap between constrained mask and detection box region
            box_region_mask = constrained_mask[max(0, ymin):min(h, ymax), max(0, xmin):min(w, xmax)]
            overlap_px = np.count_nonzero(box_region_mask > 50)

            if overlap_px < 100:
                logger.warning("Sanity check failed: Mask has insufficient overlap with Grounding DINO box.")
                return None

        if np.count_nonzero(constrained_mask > 50) < 200:
            logger.warning("Sanity check failed: Constrained mask is too small.")
            return None

        return constrained_mask

    def segment_garment_mask(
        self,
        image: Image.Image,
        category_prompt: str = "top"
    ) -> Optional[np.ndarray]:
        """
        Runs Grounding DINO with category_prompt to get bounding box,
        then runs SAM 2 to generate raw mask.
        Validates, constrains, and refines mask.
        Returns None if valid mask cannot be generated (NO fake region-mask fallback).
        """
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        w, h = image.size
        rgb_img = image.convert("RGB")

        box, confidence = self.detect_garment_with_confidence(rgb_img, category_prompt=category_prompt)
        
        if box is None or not self._sam2_loaded:
            logger.warning(f"Garment detection box not found or SAM 2 not loaded for prompt '{category_prompt}'.")
            return None

        raw_mask = self.generate_sam2_raw_mask(rgb_img, box)
        if raw_mask is None:
            return None

        # Refine mask gently (small morphological operations + light feathering)
        refined_mask = self.refine_mask(raw_mask, h, w)

        # Apply sanity checks and trim pixels far outside detection box
        validated_mask = self.validate_and_constrain_mask(refined_mask, box, h, w)
        return validated_mask

    def process_model_garment(
        self,
        image: Image.Image,
        category_prompt: str = "top",
        target_size: Tuple[int, int] = (768, 1024),
        crop_margin: int = 15,
        canvas_margin: int = 20
    ) -> Dict[str, Any]:
        """
        Applies Grounded SAM 2 mask to product image, crops with margin,
        preserves aspect ratio, and centers on 768x1024 RGBA canvas.
        """
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        cat_clean = (category_prompt or "").strip().lower()
        is_dress = cat_clean in ["dress", "frock", "gown", "overall", "one-piece"]
        prompt_text = "dress. midi dress. full dress. woman dress." if is_dress else category_prompt

        mask = self.segment_garment_mask(image, category_prompt=prompt_text)

        if mask is None or np.count_nonzero(mask) == 0:
            return {
                "success": False,
                "error": f"Grounded SAM 2 failed to generate a valid garment mask for prompt '{category_prompt}'."
            }

        np_img = np.array(image).copy()
        np_img[:, :, 3] = np.minimum(np_img[:, :, 3], mask)
        masked_img = Image.fromarray(np_img, mode="RGBA")

        non_zero = np.argwhere(mask > 50)
        min_y, min_x = non_zero.min(axis=0)
        max_y, max_x = non_zero.max(axis=0)

        width, height = image.size
        left = max(0, int(min_x) - crop_margin)
        top = max(0, int(min_y) - crop_margin)
        right = min(width, int(max_x) + 1 + crop_margin)
        bottom = min(height, int(max_y) + 1 + crop_margin)

        cropped_garment = masked_img.crop((left, top, right, bottom))

        target_w, target_h = target_size
        crop_w, crop_h = cropped_garment.size

        avail_w = max(1, target_w - (2 * canvas_margin))
        avail_h = max(1, target_h - (2 * canvas_margin))

        scale = min(avail_w / crop_w, avail_h / crop_h)
        new_w = max(1, int(crop_w * scale))
        new_h = max(1, int(crop_h * scale))

        resized = cropped_garment.resize((new_w, new_h), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

        paste_x = (target_w - new_w) // 2
        if is_dress:
            # Top-anchor dress near shoulder height on 768x1024 canvas
            paste_y = min(canvas_margin + 10, (target_h - new_h) // 2)
        else:
            paste_y = (target_h - new_h) // 2

        canvas.paste(resized, (paste_x, paste_y), resized)

        filename = f"garment_{uuid.uuid4().hex[:12]}.png"
        filepath = os.path.join(self.output_dir, filename)
        canvas.save(filepath, format="PNG")

        # Save required debug artifacts for dress verification
        if is_dress:
            try:
                image.convert("RGB").save(os.path.join(self.output_dir, "dress_original.png"))
                Image.fromarray(mask, mode="L").save(os.path.join(self.output_dir, "dress_mask.png"))
                canvas.save(os.path.join(self.output_dir, "dress_grounded_sam2.png"))
            except Exception as e_dbg:
                logger.warning(f"Could not save dress debug files: {e_dbg}")

        return {
            "success": True,
            "processed_image_path": os.path.abspath(filepath),
            "filename": filename,
            "relative_path": os.path.join("processed_garments", filename),
            "canvas_size": target_size,
            "processing_method": "grounded_sam2",
            "garment_category": category_prompt
        }

    def segment_model_worn_garment(
        self,
        image_input: Union[str, Image.Image, np.ndarray],
        category_prompt: str = "top",
        save_debug: bool = True
    ) -> Dict[str, Any]:
        """
        Garment-specific segmentation pipeline for model-worn clothing.
        Flow: Model-worn image -> Grounding DINO -> Detect requested garment -> Bounding box -> SAM 2 -> Garment mask
        Saves binary garment mask and debug visualization (bounding box + mask overlay).
        """
        if isinstance(image_input, str):
            image = Image.open(image_input)
        elif isinstance(image_input, np.ndarray):
            image = Image.fromarray(image_input)
        else:
            image = image_input

        if image.mode != "RGBA":
            image = image.convert("RGBA")

        w, h = image.size
        rgb_img = image.convert("RGB")

        box, confidence = self.detect_garment_with_confidence(rgb_img, category_prompt=category_prompt)
        mask = None
        if box is not None:
            mask = self.segment_garment_mask(image, category_prompt=category_prompt)

        if mask is None or np.count_nonzero(mask) == 0:
            return {
                "success": False,
                "error": f"Grounded SAM 2 failed to generate a valid garment mask for prompt '{category_prompt}'."
            }

        # Save binary mask
        uid = uuid.uuid4().hex[:12]
        mask_filename = f"garment_mask_{uid}.png"
        mask_path = os.path.join(self.output_dir, mask_filename)
        Image.fromarray(mask, mode="L").save(mask_path, format="PNG")

        # Create debug visualization
        debug_path = None
        if save_debug:
            try:
                import cv2
                debug_img = np.array(rgb_img).copy()
                mask_bool = mask > 50
                green_overlay = debug_img.copy()
                green_overlay[mask_bool] = [0, 255, 0]
                cv2.addWeighted(green_overlay, 0.4, debug_img, 0.6, 0, debug_img)

                if box is not None:
                    xmin, ymin, xmax, ymax = [int(v) for v in box]
                    cv2.rectangle(debug_img, (xmin, ymin), (xmax, ymax), (255, 0, 0), 3)
                    score_str = f" {confidence:.2f}" if confidence is not None else ""
                    label = f"{category_prompt}{score_str}"
                    cv2.putText(
                        debug_img,
                        label,
                        (xmin, max(ymin - 10, 25)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (255, 0, 0),
                        2,
                        cv2.LINE_AA
                    )

                debug_filename = f"garment_debug_{uid}.png"
                debug_path = os.path.join(self.output_dir, debug_filename)
                Image.fromarray(debug_img).save(debug_path, format="PNG")
            except Exception as e:
                logger.error(f"Error creating debug visualization: {e}", exc_info=True)

        return {
            "success": True,
            "garment_prompt": category_prompt,
            "detected_box": box,
            "confidence_score": confidence,
            "mask_output_path": os.path.abspath(mask_path),
            "debug_visualization_path": os.path.abspath(debug_path) if debug_path else None
        }

# Instantiate modular service singleton
garment_segmenter = GarmentSegmenterService()
