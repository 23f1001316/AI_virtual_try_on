import os
import uuid
import logging
from typing import Dict, Any, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw
import cv2

logger = logging.getLogger(__name__)

class PersonParserService:
    """
    Modular Person Human Parsing & Clothing Inpainting Mask Generation Service.
    Generates exact replacement masks for Virtual Try-On depending on garment category:
    - 'top': Upper body clothing mask (preserves pants/jeans).
    - 'dress': Full dress replacement mask (REPLACES upper clothing AND lower pants/jeans/skirt
               down through hips and legs to dress hemline, preserving head, face, arms, lower legs/shoes, background).
    """
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(base_dir, "processed_persons")
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def protect_hand_skin_occlusion(
        self,
        orig_img: Image.Image,
        mask: np.ndarray,
        category: str = "top"
    ) -> np.ndarray:
        """
        Detects hands/arms crossing over the torso area and excludes small isolated hand blobs
        from the upper garment mask, ensuring legs/pants or bare thighs under a dress are NEVER unmasked.
        """
        category_clean = (category or "").strip().lower()
        is_dress = category_clean in ["dress", "frock", "gown", "overall", "one-piece"]

        # For full-body dresses, do not perform aggressive skin subtraction over the skirt region
        if is_dress:
            return mask

        try:
            np_img = np.array(orig_img.convert("RGB"))
            hsv = cv2.cvtColor(np_img, cv2.COLOR_RGB2HSV)
            lower_skin = np.array([0, 20, 70], dtype=np.uint8)
            upper_skin = np.array([25, 170, 255], dtype=np.uint8)
            skin_mask = cv2.inRange(hsv, lower_skin, upper_skin)

            h, w = mask.shape
            roi_mask = np.zeros((h, w), dtype=np.uint8)
            # Only check narrow waist/chest region for hand crossing
            roi_top = int(h * 0.32)
            roi_bottom = int(h * 0.58)
            roi_mask[roi_top:roi_bottom, :] = 255

            hands_skin = cv2.bitwise_and(skin_mask, roi_mask)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            hands_skin = cv2.morphologyEx(hands_skin, cv2.MORPH_OPEN, kernel)

            contours, _ = cv2.findContours(hands_skin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            clean_hands = np.zeros((h, w), dtype=np.uint8)
            max_hand_area = int(0.03 * h * w)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                # Only keep small isolated hand blobs, not large lower-body skin regions
                if 200 < area < max_hand_area:
                    cv2.drawContours(clean_hands, [cnt], -1, 255, -1)

            protected_mask = mask.copy()
            protected_mask[clean_hands > 127] = 0
            return protected_mask
        except Exception as e:
            logger.warning(f"Hand skin occlusion protection encountered exception: {e}")
            return mask

    def generate_geometric_fallback_mask(
        self,
        img_size: Tuple[int, int],
        category: str = "top",
        person_box: Optional[list] = None,
        dress_length: str = "midi"
    ) -> np.ndarray:
        """
        Creates a clean, human-proportional anatomical mask with category-specific silhouette.
        img_size: (width, height)
        category: 'top', 'dress', or 'bottom'
        person_box: [xmin, ymin, xmax, ymax]
        """
        w, h = img_size
        mask = np.zeros((h, w), dtype=np.uint8)

        if person_box and len(person_box) == 4:
            xmin, ymin, xmax, ymax = [int(v) for v in person_box]
            pw = max(50, xmax - xmin)
            ph = max(100, ymax - ymin)
        else:
            xmin, ymin = int(w * 0.15), int(h * 0.08)
            pw, ph = int(w * 0.70), int(h * 0.84)
            xmax, ymax = xmin + pw, ymin + ph

        shoulder_y = ymin + int(ph * 0.18)
        waist_y = ymin + int(ph * 0.48)
        hip_y = ymin + int(ph * 0.62)

        category_clean = (category or "").strip().lower()

        if category_clean == "top":
            # Upper body mask: shoulder level down to waist level
            top_y = shoulder_y
            bottom_y = min(h, waist_y)
            margin_x = int(pw * 0.08)
            left_x = max(0, xmin - margin_x)
            right_x = min(w, xmax + margin_x)
            cv2.rectangle(mask, (left_x, top_y), (right_x, bottom_y), 255, -1)

        elif category_clean in ["bottom", "skirt", "pants", "jeans", "trousers", "lower"]:
            # Lower body mask: waist level down to ankle/feet level
            top_y = waist_y
            bottom_y = min(h, ymin + int(ph * 0.92))
            margin_x = int(pw * 0.10)
            left_x = max(0, xmin - margin_x)
            right_x = min(w, xmax + margin_x)
            cv2.rectangle(mask, (left_x, top_y), (right_x, bottom_y), 255, -1)

        else:
            # DRESS SILHOUETTE MASK:
            # Dynamic hemline based on dress length category
            if "mini" in dress_length:
                dress_hem_y = min(h, ymin + int(ph * 0.70))
            elif "maxi" in dress_length or "gown" in dress_length:
                dress_hem_y = min(h, ymin + int(ph * 0.96))
            else:
                dress_hem_y = min(h, ymin + int(ph * 0.90))

            margin_x = int(pw * 0.08)
            left_x = max(0, xmin - margin_x)
            right_x = min(w, xmax + margin_x)

            top_y = shoulder_y
            bottom_y = min(h, dress_hem_y)

            # Flared dress hem width (wider than hips to preserve dress silhouette)
            skirt_flare_x = int(pw * 0.15)
            left_hem_x = max(0, left_x - skirt_flare_x)
            right_hem_x = min(w, right_x + skirt_flare_x)

            # Polygon contour points for full continuous dress silhouette
            poly_points = np.array([
                [left_x, top_y],               # Shoulder left
                [right_x, top_y],              # Shoulder right
                [right_x + int(pw * 0.06), waist_y], # Waist right
                [right_hem_x, bottom_y],       # Skirt hem right
                [left_hem_x, bottom_y],        # Skirt hem left
                [left_x - int(pw * 0.06), waist_y]   # Waist left
            ], dtype=np.int32)

            cv2.fillPoly(mask, [poly_points], 255)

        # Smooth mask edges gently
        mask = cv2.GaussianBlur(mask, (7, 7), 0)
        _, mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
        return mask

    def parse_and_create_mask(
        self,
        person_image_path: str,
        category: str = "top",
        person_box: Optional[list] = None,
        dress_length: str = "midi"
    ) -> Dict[str, Any]:
        """
        Parses person image and generates the exact clothing replacement mask & debug visualization.
        """
        if not os.path.exists(person_image_path):
            raise FileNotFoundError(f"Person image not found at {person_image_path}")

        orig_img = Image.open(person_image_path).convert("RGB")
        w, h = orig_img.size

        category_clean = category.strip().lower()
        is_dress = category_clean in ["dress", "frock", "gown", "overall", "one-piece"]
        is_bottom = category_clean in ["bottom", "skirt", "pants", "jeans", "trousers", "lower"]

        raw_mask = None
        segmentation_source = "neural_sam2"

        # Attempt neural segmentation via Grounding DINO + SAM 2
        try:
            from services.garment_segmenter import garment_segmenter
            if garment_segmenter.is_available():
                if is_dress:
                    # Detect upper clothing (top) and lower clothing (pants/jeans/skirt)
                    up_box, _ = garment_segmenter.detect_garment_with_confidence(
                        orig_img, category_prompt="upper clothing. shirt. top."
                    )
                    low_box, _ = garment_segmenter.detect_garment_with_confidence(
                        orig_img, category_prompt="pants. jeans. trousers. skirt."
                    )

                    up_mask = garment_segmenter.generate_sam2_raw_mask(orig_img, up_box) if up_box else None
                    low_mask = garment_segmenter.generate_sam2_raw_mask(orig_img, low_box) if low_box else None

                    combined = np.zeros((h, w), dtype=np.uint8)
                    if up_mask is not None:
                        combined = np.maximum(combined, up_mask)
                    if low_mask is not None:
                        combined = np.maximum(combined, low_mask)

                    if np.count_nonzero(combined > 50) > 500:
                        contours, _ = cv2.findContours(combined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                        if contours:
                            all_pts = np.vstack(contours)
                            xmin_c = int(all_pts[:, 0, 0].min())
                            xmax_c = int(all_pts[:, 0, 0].max())
                            ymin_c = int(all_pts[:, 0, 1].min())
                            ymax_c = int(all_pts[:, 0, 1].max())

                            cw = max(50, xmax_c - xmin_c)
                            ch = max(100, ymax_c - ymin_c)

                            # Dynamic dress hemline covering pants completely
                            if "mini" in dress_length:
                                dress_hem_y = min(h, ymin_c + int(ch * 0.75))
                            elif "maxi" in dress_length or "gown" in dress_length:
                                dress_hem_y = min(h, max(ymax_c + 20, int(h * 0.95)))
                            else:
                                dress_hem_y = min(h, max(ymax_c + 10, int(h * 0.90)))

                            waist_y = ymin_c + int(ch * 0.40)

                            skirt_flare_x = int(cw * 0.15)
                            left_hem_x = max(0, xmin_c - skirt_flare_x)
                            right_hem_x = min(w, xmax_c + skirt_flare_x)

                            poly_points = np.array([
                                [xmin_c, ymin_c],                     # Shoulder left
                                [xmax_c, ymin_c],                     # Shoulder right
                                [xmax_c + int(cw * 0.06), waist_y],   # Waist right
                                [right_hem_x, dress_hem_y],           # Dress hem right
                                [left_hem_x, dress_hem_y],            # Dress hem left
                                [xmin_c - int(cw * 0.06), waist_y]    # Waist left
                            ], dtype=np.int32)

                            dress_hull_mask = np.zeros((h, w), dtype=np.uint8)
                            cv2.fillPoly(dress_hull_mask, [poly_points], 255)
                            
                            # Combine neural clothing regions with solid dress skirt hull to ensure pants are 100% covered
                            raw_mask = np.maximum(combined, dress_hull_mask)
                            logger.info(f"Successfully generated solid A-line full-dress mask hull covering pants completely.")
                    else:
                        logger.warning("Neural dress components detection yielded insufficient pixels. Using geometric dress parser.")

                elif is_bottom:
                    # Detect lower clothing only
                    low_box, _ = garment_segmenter.detect_garment_with_confidence(
                        orig_img, category_prompt="pants. jeans. trousers. skirt."
                    )
                    if low_box:
                        raw_mask = garment_segmenter.generate_sam2_raw_mask(orig_img, low_box)
                else:
                    # Top category: Detect upper clothing only
                    up_box, _ = garment_segmenter.detect_garment_with_confidence(
                        orig_img, category_prompt="upper clothing. shirt. top."
                    )
                    if up_box:
                        raw_mask = garment_segmenter.generate_sam2_raw_mask(orig_img, up_box)
        except Exception as e:
            logger.warning(f"Neural parser encountered exception; falling back to geometric dress parser: {e}")
            raw_mask = None

        if raw_mask is None or np.count_nonzero(raw_mask > 50) < 500:
            segmentation_source = "geometric_anatomical"
            raw_mask = self.generate_geometric_fallback_mask(
                img_size=(w, h),
                category=category_clean,
                person_box=person_box,
                dress_length=dress_length
            )

        # Apply hand skin occlusion protection safely
        raw_mask = self.protect_hand_skin_occlusion(orig_img, raw_mask, category=category_clean)

        # Refine final mask (smooth edges)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        refined_mask = cv2.morphologyEx(raw_mask, cv2.MORPH_CLOSE, kernel)
        refined_mask = cv2.GaussianBlur(refined_mask, (5, 5), 0)
        _, final_mask_binary = cv2.threshold(refined_mask, 100, 255, cv2.THRESH_BINARY)

        # 1. Save PNG Inpainting Mask (White 255 = Replace region, Black 0 = Keep region)
        mask_filename = f"person_mask_{uuid.uuid4().hex[:12]}.png"
        mask_filepath = os.path.join(self.output_dir, mask_filename)

        mask_pil = Image.fromarray(final_mask_binary, mode="L")
        mask_pil.save(mask_filepath, format="PNG")

        # Also save RGBA layer format for Gradio Imageeditor compatibility (White with Alpha)
        rgba_mask_filename = f"person_mask_rgba_{uuid.uuid4().hex[:12]}.png"
        rgba_mask_filepath = os.path.join(self.output_dir, rgba_mask_filename)

        rgba_arr = np.zeros((h, w, 4), dtype=np.uint8)
        rgba_arr[final_mask_binary > 127] = [255, 255, 255, 255] # White filled inpaint zone
        rgba_pil = Image.fromarray(rgba_arr, mode="RGBA")
        rgba_pil.save(rgba_mask_filepath, format="PNG")

        # 2. Save Debug Visualization Overlay (Original Person + Red Highlight on Mask Zone)
        parsed_filename = f"person_parsed_{uuid.uuid4().hex[:12]}.png"
        parsed_filepath = os.path.join(self.output_dir, parsed_filename)

        np_orig = np.array(orig_img)
        overlay = np_orig.copy()
        # Red highlight over inpaint mask area
        red_color = np.array([255, 0, 0], dtype=np.uint8)
        mask_indices = final_mask_binary > 127
        overlay[mask_indices] = (0.5 * np_orig[mask_indices] + 0.5 * red_color).astype(np.uint8)

        # Draw annotation banner at top of visualization image
        vis_pil = Image.fromarray(overlay, mode="RGB")
        draw_vis = ImageDraw.Draw(vis_pil)
        cat_label = "DRESS (Full-Body: Top + Jeans Replaced)" if is_dress else "TOP (Upper-Body Only)"
        draw_vis.rectangle([0, 0, w, 40], fill=(0, 0, 0))
        draw_vis.text((15, 10), f"Parser Output: {cat_label} | Source: {segmentation_source}", fill=(255, 255, 255))
        vis_pil.save(parsed_filepath, format="PNG")

        print(f"[PersonParser] Generated {category_clean.upper()} mask: {mask_filename} (Source: {segmentation_source})")

        return {
            "success": True,
            "mask_path": os.path.abspath(mask_filepath),
            "mask_filename": mask_filename,
            "rgba_mask_path": os.path.abspath(rgba_mask_filepath),
            "rgba_mask_filename": rgba_mask_filename,
            "parsed_path": os.path.abspath(parsed_filepath),
            "parsed_filename": parsed_filename,
            "category": "dress" if is_dress else "top",
            "segmentation_source": segmentation_source,
            "lower_body_replaced": is_dress
        }

person_parser = PersonParserService()
