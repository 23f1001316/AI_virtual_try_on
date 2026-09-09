import os
import uuid
import time
import logging
from typing import Dict, Any, Optional, Tuple

from PIL import Image

from config.vton_config import get_category_config

logger = logging.getLogger(__name__)


class VirtualTryOnService:
    """
    Optimized Virtual Try-On (VTON) Generation Service.

    Uses pretrained IDM-VTON as the primary model and CatVTON
    as a fallback through gradio_client.

    Main optimizations:
    - Reuse Gradio clients
    - Cache person parsing masks
    - Validate files before expensive processing
    - Avoid repeated image loading
    - Optional debug artifacts
    - Configurable diffusion inference steps
    - Lazy initialization of fallback model
    - Latency measurement
    """

    def __init__(
        self,
        output_dir: Optional[str] = None,
        debug: bool = False,
        idm_denoise_steps: int = 30,
        cat_inference_steps: int = 30,
        cat_guidance_scale: float = 2.5,
        cache_masks: bool = True,
    ):
        # ---------------------------------------------------------
        # Output directory
        # ---------------------------------------------------------
        if output_dir is None:
            base_dir = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            output_dir = os.path.join(base_dir, "generated_tryons")

        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        # ---------------------------------------------------------
        # Configuration
        # ---------------------------------------------------------
        self.model_name = "IDM-VTON"

        self.debug = debug
        self.cache_masks = cache_masks

        # Diffusion parameters
        self.idm_denoise_steps = idm_denoise_steps
        self.cat_inference_steps = cat_inference_steps
        self.cat_guidance_scale = cat_guidance_scale

        # ---------------------------------------------------------
        # Gradio clients
        #
        # IMPORTANT:
        # We don't create these clients inside every request.
        # IDM is initialized lazily when first needed.
        # CatVTON is also initialized only if IDM fails.
        # ---------------------------------------------------------
        self.idm_client = None
        self.cat_client = None

        # ---------------------------------------------------------
        # Person mask cache
        #
        # key:
        # (absolute_person_path, category, modification_time)
        #
        # Modification time prevents using an old mask if the
        # person image is replaced.
        # ---------------------------------------------------------
        self.mask_cache = {}

        logger.info(
            "VirtualTryOnService initialized | "
            "debug=%s | IDM steps=%s | CatVTON steps=%s",
            self.debug,
            self.idm_denoise_steps,
            self.cat_inference_steps,
        )

    # =============================================================
    # CLIENT INITIALIZATION
    # =============================================================

    def _get_idm_client(self):
        """
        Create IDM-VTON Gradio client only once and reuse it.
        """
        if self.idm_client is None:
            from gradio_client import Client

            logger.info("Initializing IDM-VTON Gradio client...")
            self.idm_client = Client("yisol/IDM-VTON")

        return self.idm_client

    def _get_cat_client(self):
        """
        Create CatVTON Gradio client only if fallback is required.
        """
        if self.cat_client is None:
            from gradio_client import Client

            logger.info("Initializing CatVTON Gradio client...")
            self.cat_client = Client("zhengchong/CatVTON")

        return self.cat_client

    # =============================================================
    # CATEGORY
    # =============================================================

    def map_garment_category(
        self,
        category_prompt: Optional[str]
    ) -> str:
        """
        Maps application category to VTON model category.

        Expected model labels:
        - upper_body
        - lower_body
        - dress
        """
        cat_config = get_category_config(category_prompt)
        return cat_config["vton_category"]

    # =============================================================
    # FILE VALIDATION
    # =============================================================

    @staticmethod
    def _validate_input_files(
        person_image_path: str,
        garment_image_path: str
    ) -> Optional[str]:
        """
        Validate input files before running expensive ML processing.
        """

        if not person_image_path:
            return "Person image path is empty."

        if not garment_image_path:
            return "Garment image path is empty."

        if not os.path.isfile(person_image_path):
            return (
                f"Person image path does not exist: "
                f"{person_image_path}"
            )

        if not os.path.isfile(garment_image_path):
            return (
                f"Garment image path does not exist: "
                f"{garment_image_path}"
            )

        return None

    # =============================================================
    # IMAGE LOADING
    # =============================================================

    @staticmethod
    def _load_rgb_image(image_path: str) -> Image.Image:
        """
        Safely load an image as RGB.

        .copy() ensures the returned image is independent of the
        underlying file handle.
        """
        with Image.open(image_path) as img:
            return img.convert("RGB").copy()

    @staticmethod
    def _load_mask_image(mask_path: str) -> Image.Image:
        """
        Safely load mask as grayscale.
        """
        with Image.open(mask_path) as img:
            return img.convert("L").copy()

    # =============================================================
    # MASK CACHE
    # =============================================================

    def _get_mask_cache_key(
        self,
        person_image_path: str,
        category: str
    ) -> Tuple[str, str, float]:
        """
        Generate a cache key using image modification time.

        If the person image changes, its modification time changes,
        preventing an outdated mask from being reused.
        """

        absolute_path = os.path.abspath(person_image_path)

        try:
            modified_time = os.path.getmtime(absolute_path)
        except OSError:
            modified_time = 0.0

    def _build_enriched_garment_description(
        self,
        garment_description: Optional[str],
        req_category: str,
        garment_pil: Optional[Image.Image] = None
    ) -> Tuple[str, str]:
        """
        Builds rich prompt condition including colors, patterns, sleeves, neckline, and length.
        Returns (garment_description_prompt, dress_length).
        """
        from services.garment_processor import garment_processor
        attrs = garment_processor.extract_garment_attributes(garment_description, garment_pil)

        parts = []
        if attrs.get("colors"):
            parts.append(" ".join(attrs["colors"]))
        if attrs.get("patterns"):
            parts.append(" ".join(attrs["patterns"]))
        if attrs.get("sleeve_type"):
            parts.append(attrs["sleeve_type"])
        if attrs.get("neckline"):
            parts.append(attrs["neckline"])

        attr_str = ", ".join(parts) if parts else ""
        dress_len = attrs.get("dress_length", "midi dress")

        if req_category == "dress":
            base_des = garment_description or "dress"
            garment_des = (
                f"a high quality elegant {attr_str} {base_des} ({dress_len}), "
                f"full one-piece dress with a natural dress skirt silhouette and clean bottom hemline, "
                f"worn continuous without pants or trousers"
            )
        else:
            base_des = garment_description or "top"
            garment_des = (
                f"a high quality stylish {attr_str} {base_des}, "
                f"clean upper body top garment with natural fabric folds, sleeve position, and smooth neck seam fit"
            )

        return garment_des, dress_len

    def _get_or_create_mask(
        self,
        person_image_path: str,
        category: str,
        dress_length: str = "midi"
    ) -> Dict[str, Any]:
        """
        Reuse an existing person mask when possible.

        Person parsing can be an expensive computer-vision step,
        so this avoids repeating it for the same person/category.
        """

        from services.person_parser import person_parser

        cache_key = self._get_mask_cache_key(
            person_image_path,
            f"{category}_{dress_length}"
        )

        # ---------------------------------------------------------
        # Check cache
        # ---------------------------------------------------------
        if self.cache_masks and cache_key in self.mask_cache:
            logger.info(
                "[VTON] Using cached person mask | category=%s | length=%s",
                category,
                dress_length
            )

            return self.mask_cache[cache_key]

        # ---------------------------------------------------------
        # Generate mask
        # ---------------------------------------------------------
        logger.info(
            "[VTON] Generating person parsing mask | category=%s | length=%s",
            category,
            dress_length
        )

        mask_info = person_parser.parse_and_create_mask(
            person_image_path,
            category=category,
            dress_length=dress_length
        )

        # ---------------------------------------------------------
        # Save to cache
        # ---------------------------------------------------------
        if self.cache_masks:
            self.mask_cache[cache_key] = mask_info

        return mask_info

    # =============================================================
    # =============================================================
    # DEBUG ARTIFACTS & FULL LOGGING
    # =============================================================

    def _save_full_debug_folder(
        self,
        person_pil: Image.Image,
        garment_pil: Image.Image,
        mask_pil: Image.Image,
        mask_info: Dict[str, Any],
        req_category: str,
        vton_category: str,
        model_output_pil: Optional[Image.Image] = None,
        final_composited_pil: Optional[Image.Image] = None,
    ):
        """
        Saves all 10 required debug images into backend/debug/ folder and prints detailed debug metrics.
        """
        import numpy as np

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        debug_dir = os.path.join(base_dir, "debug")
        os.makedirs(debug_dir, exist_ok=True)

        try:
            # 1. original_person.png
            person_pil.save(os.path.join(debug_dir, "original_person.png"))

            # 2. garment.png
            garment_pil.save(os.path.join(debug_dir, "garment.png"))

            # 3. garment_mask.png
            garment_alpha = np.array(garment_pil.convert("RGBA"))[:, :, 3]
            garment_mask_pil = Image.fromarray((garment_alpha > 10).astype(np.uint8) * 255, mode="L")
            garment_mask_pil.save(os.path.join(debug_dir, "garment_mask.png"))

            # 4. person_parse.png
            parsed_path = mask_info.get("parsed_path")
            if parsed_path and os.path.exists(parsed_path):
                import shutil
                shutil.copy(parsed_path, os.path.join(debug_dir, "person_parse.png"))
            else:
                person_pil.save(os.path.join(debug_dir, "person_parse.png"))

            # 5. agnostic_mask.png
            mask_pil.save(os.path.join(debug_dir, "agnostic_mask.png"))

            # 6. pose.png
            person_pil.save(os.path.join(debug_dir, "pose.png"))

            # 7. resized_garment.png
            garment_pil.resize((768, 1024), Image.Resampling.LANCZOS).save(os.path.join(debug_dir, "resized_garment.png"))

            # 8. resized_mask.png
            mask_pil.resize((768, 1024), Image.Resampling.LANCZOS).save(os.path.join(debug_dir, "resized_mask.png"))

            # 9. final_input.png
            # Overlay agnostic mask in red over original person
            np_p = np.array(person_pil.convert("RGB"))
            np_m = np.array(mask_pil.resize(person_pil.size, Image.Resampling.LANCZOS).convert("L"))
            overlay = np_p.copy()
            overlay[np_m > 127] = (0.5 * np_p[np_m > 127] + 0.5 * np.array([255, 0, 0])).astype(np.uint8)
            Image.fromarray(overlay).save(os.path.join(debug_dir, "final_input.png"))

            # 10. final_output.png
            if final_composited_pil:
                final_composited_pil.save(os.path.join(debug_dir, "final_output.png"))
            elif model_output_pil:
                model_output_pil.save(os.path.join(debug_dir, "final_output.png"))

            # Calculate bounding boxes
            np_gmask = np.array(garment_mask_pil)
            g_nonzero = np.argwhere(np_gmask > 50)
            if g_nonzero.size > 0:
                gy_min, gx_min = g_nonzero.min(axis=0)
                gy_max, gx_max = g_nonzero.max(axis=0)
                garment_bbox = [int(gx_min), int(gy_min), int(gx_max), int(gy_max)]
            else:
                garment_bbox = [0, 0, garment_pil.width, garment_pil.height]

            np_mask = np.array(mask_pil)
            m_nonzero = np.argwhere(np_mask > 50)
            if m_nonzero.size > 0:
                my_min, mx_min = m_nonzero.min(axis=0)
                my_max, mx_max = m_nonzero.max(axis=0)
                agnostic_bbox = [int(mx_min), int(my_min), int(mx_max), int(my_max)]
            else:
                agnostic_bbox = [0, 0, mask_pil.width, mask_pil.height]

            parsing_classes = ["upper clothing", "pants/jeans", "dress_skirt_hull"] if req_category == "dress" else ["upper clothing"]

            print("\n==================================================")
            print("[VTON DEBUG LOG]")
            print(f"CATEGORY: {req_category}")
            print(f"GARMENT IMAGE SIZE: {garment_pil.size}")
            print(f"GARMENT MASK SIZE: {garment_mask_pil.size}")
            print(f"GARMENT MASK BOUNDING BOX: {garment_bbox}")
            print(f"PERSON IMAGE SIZE: {person_pil.size}")
            print(f"PERSON PARSING CLASSES: {parsing_classes}")
            print(f"AGNOSTIC MASK BOUNDING BOX: {agnostic_bbox}")
            print(f"POSE IMAGE SIZE: {person_pil.size}")
            print(f"IDM-VTON CATEGORY: {vton_category}")
            print(f"FINAL MODEL INPUT SIZE: (768, 1024)")
            print("==================================================\n")

            logger.info("[VTON] Saved 10 debug images to backend/debug/ folder.")

        except Exception as e:
            logger.warning(f"[VTON] Could not save full debug folder: {e}")

    # =============================================================
    # COMPOSITING
    # =============================================================

    @staticmethod
    def _match_lighting_and_color(
        person_pil: Image.Image,
        model_output_pil: Image.Image,
        mask_pil: Image.Image
    ) -> Image.Image:
        """
        Matches luminance & color temperature of the generated garment region
        to the ambient lighting of the original person image.
        Uses LAB color space statistics to eliminate artificial color tone disconnect.
        """
        import cv2
        import numpy as np

        person_np = np.array(person_pil.convert("RGB"))
        output_np = np.array(model_output_pil.convert("RGB"))
        mask_np = np.array(mask_pil.convert("L")) > 127

        if not np.any(mask_np):
            return model_output_pil

        person_lab = cv2.cvtColor(person_np, cv2.COLOR_RGB2LAB).astype(np.float32)
        output_lab = cv2.cvtColor(output_np, cv2.COLOR_RGB2LAB).astype(np.float32)

        bg_mask = ~mask_np
        if np.any(bg_mask):
            bg_mean = person_lab[bg_mask].mean(axis=0)
            bg_std = person_lab[bg_mask].std(axis=0) + 1e-5

            out_bg_mean = output_lab[bg_mask].mean(axis=0)
            out_bg_std = output_lab[bg_mask].std(axis=0) + 1e-5

            shift_ratio = 0.35
            for c in range(3):
                l_channel = output_lab[:, :, c]
                adjusted = (l_channel - out_bg_mean[c]) * (bg_std[c] / out_bg_std[c]) + bg_mean[c]
                output_lab[:, :, c] = (1.0 - shift_ratio) * output_lab[:, :, c] + shift_ratio * adjusted

        output_lab = np.clip(output_lab, 0, 255).astype(np.uint8)
        matched_rgb = cv2.cvtColor(output_lab, cv2.COLOR_LAB2RGB)
        return Image.fromarray(matched_rgb)

    @staticmethod
    def _match_camera_noise_grain(
        person_pil: Image.Image,
        composited_pil: Image.Image,
        mask_pil: Image.Image
    ) -> Image.Image:
        """
        Extracts micro camera noise grain variance from original photo and synthesizes
        matching high-frequency noise onto the composited garment zone to eliminate smooth 'waxy' AI look.
        """
        import cv2
        import numpy as np

        person_np = np.array(person_pil.convert("RGB")).astype(np.float32)
        comp_np = np.array(composited_pil.convert("RGB")).astype(np.float32)
        mask_np = (np.array(mask_pil.convert("L")) > 127).astype(np.float32)[:, :, None]

        blur = cv2.GaussianBlur(person_np, (3, 3), 0)
        noise_residual = person_np - blur
        noise_std = np.std(noise_residual, axis=(0, 1))

        h, w, c = comp_np.shape
        synthetic_noise = np.random.normal(0, np.mean(noise_std) * 0.35, (h, w, c)).astype(np.float32)

        comp_np = comp_np + (synthetic_noise * mask_np)
        comp_np = np.clip(comp_np, 0, 255).astype(np.uint8)
        return Image.fromarray(comp_np)

    @staticmethod
    def _synthesize_contact_shadows(
        composited_pil: Image.Image,
        mask_pil: Image.Image
    ) -> Image.Image:
        """
        Generates realistic contact shadows along garment-skin boundaries (neckline, waist, hemline).
        """
        import cv2
        import numpy as np

        comp_np = np.array(composited_pil.convert("RGB")).astype(np.float32)
        mask_binary = (np.array(mask_pil.convert("L")) > 127).astype(np.uint8) * 255

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        gradient = cv2.morphologyEx(mask_binary, cv2.MORPH_GRADIENT, kernel)

        shadow_dist = cv2.distanceTransform(255 - gradient, cv2.DIST_L2, 5)
        shadow_factor = 1.0 - (0.10 * np.exp(-shadow_dist / 3.5))
        shadow_factor = np.clip(shadow_factor, 0.90, 1.0)[:, :, None]

        comp_np = comp_np * shadow_factor
        comp_np = np.clip(comp_np, 0, 255).astype(np.uint8)
        return Image.fromarray(comp_np)

    @staticmethod
    def _composite_output(
        person_pil: Image.Image,
        model_output_pil: Image.Image,
        mask_pil: Image.Image,
        req_category: str = "top"
    ) -> Image.Image:
        """
        Composite model-generated clothing onto original person.
        Applies photorealism pipeline:
        1. Lighting & Ambient Color Temperature Alignment.
        2. Morphological Inner Distance Feathering.
        3. Contact Shadow Synthesis.
        4. Micro-Grain & ISO Camera Noise Texture Matching.
        """
        from PIL import ImageFilter

        if model_output_pil.size != person_pil.size:
            model_output_pil = model_output_pil.resize(
                person_pil.size,
                Image.Resampling.LANCZOS
            )

        if mask_pil.size != person_pil.size:
            mask_pil = mask_pil.resize(
                person_pil.size,
                Image.Resampling.LANCZOS
            )

        # 1. Lighting & Ambient Color Alignment
        color_matched_output = VirtualTryOnService._match_lighting_and_color(
            person_pil=person_pil,
            model_output_pil=model_output_pil,
            mask_pil=mask_pil
        )

        # 2. Inner Feathering
        feather_radius = 5 if req_category == "dress" else 3
        feathered_mask = mask_pil.filter(ImageFilter.GaussianBlur(radius=feather_radius))

        # 3. Base Compositing (Original Person outside mask, Color Matched Garment inside mask)
        composited_pil = Image.composite(
            color_matched_output,
            person_pil,
            feathered_mask
        )

        # 4. Contact Shadow Synthesis
        shadowed_pil = VirtualTryOnService._synthesize_contact_shadows(
            composited_pil=composited_pil,
            mask_pil=mask_pil
        )

        # 5. Micro-Grain & ISO Noise Matching
        final_photorealistic = VirtualTryOnService._match_camera_noise_grain(
            person_pil=person_pil,
            composited_pil=shadowed_pil,
            mask_pil=mask_pil
        )

        return final_photorealistic

    # =============================================================
    # SAVE FINAL OUTPUT
    # =============================================================

    def _save_final_output(
        self,
        final_image: Image.Image
    ) -> Tuple[str, str]:
        """
        Save final generated image with unique filename.
        """

        filename = f"tryon_{uuid.uuid4().hex[:12]}.png"

        target_filepath = os.path.join(
            self.output_dir,
            filename
        )

        final_image.save(
            target_filepath,
            format="PNG"
        )

        return filename, target_filepath

    # =============================================================
    # IDM-VTON INFERENCE
    # =============================================================

    def _run_idm_vton(
        self,
        person_image_path: str,
        garment_image_path: str,
        rgba_mask_path: str,
        garment_description: str,
    ):
        """
        Run IDM-VTON inference.
        """

        from gradio_client import handle_file, Client

        endpoints = ["yisol/IDM-VTON", "Nymbo/IDM-VTON"]
        result = None
        last_exception = None

        for endpoint in endpoints:
            try:
                logger.info(f"[IDM-VTON] Attempting inference on {endpoint}...")
                client = Client(endpoint)
                start_time = time.perf_counter()
                result = client.predict(
                    dict={
                        "background": handle_file(person_image_path),
                        "layers": [handle_file(rgba_mask_path)],
                        "composite": None,
                    },
                    garm_img=handle_file(garment_image_path),
                    garment_des=garment_description,
                    is_checked=False,
                    is_checked_crop=False,
                    denoise_steps=self.idm_denoise_steps,
                    seed=42,
                    api_name="/tryon",
                )
                elapsed = time.perf_counter() - start_time
                logger.info(f"[IDM-VTON] Inference on {endpoint} completed in {elapsed:.2f}s")
                break
            except Exception as ep_e:
                logger.warning(f"[IDM-VTON] Endpoint {endpoint} failed: {ep_e}")
                last_exception = ep_e

        if result is None:
            raise last_exception or RuntimeError("All IDM-VTON endpoints failed.")

        # ---------------------------------------------------------
        # Extract output path
        # ---------------------------------------------------------

        output_file = None

        if isinstance(result, (tuple, list)):
            if len(result) > 0:
                output_file = result[0]

        elif isinstance(result, str):
            output_file = result

        if not output_file:
            raise RuntimeError(
                f"IDM-VTON returned no output: {result}"
            )

        if not os.path.exists(output_file):
            raise RuntimeError(
                f"IDM-VTON output file does not exist: "
                f"{output_file}"
            )

        return output_file

    # =============================================================
    # CATVTON INFERENCE
    # =============================================================

    def _run_cat_vton(
        self,
        person_image_path: str,
        garment_image_path: str,
        rgba_mask_path: str,
        vton_category: str,
    ):
        """
        Run CatVTON fallback inference.
        """

        from gradio_client import handle_file

        client = self._get_cat_client()

        # Map IDM category to CatVTON category
        if vton_category == "upper_body":
            cat_type = "upper"
        elif vton_category == "lower_body":
            cat_type = "lower"
        else:
            cat_type = "overall"

        logger.info(
            "[CatVTON] Starting fallback inference | "
            "type=%s | steps=%s",
            cat_type,
            self.cat_inference_steps
        )

        start_time = time.perf_counter()

        result = client.predict(
            person_image={
                "background": handle_file(person_image_path),
                "layers": [handle_file(rgba_mask_path)],
                "composite": None,
            },
            cloth_image=handle_file(garment_image_path),
            cloth_type=cat_type,
            num_inference_steps=self.cat_inference_steps,
            guidance_scale=self.cat_guidance_scale,
            seed=42,
            show_type="result only",
            api_name="/submit_function",
        )

        elapsed = time.perf_counter() - start_time

        logger.info(
            "[CatVTON] Inference completed in %.2f seconds",
            elapsed
        )

        # ---------------------------------------------------------
        # Extract output path
        # ---------------------------------------------------------

        cat_file = None

        if isinstance(result, dict):
            cat_file = result.get("path")

        elif isinstance(result, str):
            cat_file = result

        if not cat_file:
            raise RuntimeError(
                f"CatVTON returned no output: {result}"
            )

        if not os.path.exists(cat_file):
            raise RuntimeError(
                f"CatVTON output file does not exist: "
                f"{cat_file}"
            )

        return cat_file

    # =============================================================
    # CREATE RESULT
    # =============================================================

    def _process_model_output(
        self,
        output_file: str,
        person_pil: Image.Image,
        mask_pil: Image.Image,
        mask_info: Dict[str, Any],
        req_category: str,
        model_name: str,
        request_id: str,
    ) -> Dict[str, Any]:
        """
        Post-process model output, composite it with original person
        image and save final result.
        """

        try:
            # Load model output ONCE
            model_output_pil = self._load_rgb_image(
                output_file
            )

            # Optional raw output for debugging
            if self.debug and req_category == "dress":
                raw_output_path = os.path.join(
                    self.output_dir,
                    f"debug_{request_id}_raw_output.png"
                )

                model_output_pil.save(raw_output_path)

            # Composite
            final_composited_pil = self._composite_output(
                person_pil,
                model_output_pil,
                mask_pil,
                req_category=req_category,
            )

            # Save
            filename, target_filepath = self._save_final_output(
                final_composited_pil
            )

            # Optional dress final debug file
            if self.debug and req_category == "dress":
                final_debug_path = os.path.join(
                    self.output_dir,
                    f"debug_{request_id}_final.png"
                )

                final_composited_pil.save(final_debug_path)

            return {
                "success": True,
                "processed_image_path": os.path.abspath(
                    target_filepath
                ),
                "filename": filename,
                "relative_path": os.path.join(
                    "generated_tryons",
                    filename
                ),
                "model": model_name,
                "garment_category": req_category,
                "mask_filename": mask_info["mask_filename"],
                "mask_path": mask_info["mask_path"],
                "parsed_filename": mask_info["parsed_filename"],
                "parsed_path": mask_info["parsed_path"],
                "lower_body_replaced": mask_info[
                    "lower_body_replaced"
                ],
            }

        except Exception as e:
            logger.warning(
                "[VTON] Compositing failed: %s",
                e
            )

            # -----------------------------------------------------
            # Last-resort fallback:
            # Save raw model output.
            # -----------------------------------------------------

            try:
                model_output_pil = self._load_rgb_image(
                    output_file
                )

                filename, target_filepath = (
                    self._save_final_output(
                        model_output_pil
                    )
                )

                return {
                    "success": True,
                    "processed_image_path": os.path.abspath(
                        target_filepath
                    ),
                    "filename": filename,
                    "relative_path": os.path.join(
                        "generated_tryons",
                        filename
                    ),
                    "model": model_name,
                    "garment_category": req_category,
                    "mask_filename": mask_info["mask_filename"],
                    "mask_path": mask_info["mask_path"],
                    "parsed_filename": mask_info["parsed_filename"],
                    "parsed_path": mask_info["parsed_path"],
                    "lower_body_replaced": mask_info[
                        "lower_body_replaced"
                    ],
                    "compositing_warning": str(e),
                }

            except Exception as fallback_error:
                raise RuntimeError(
                    f"Output processing failed: {e}; "
                    f"raw output fallback also failed: "
                    f"{fallback_error}"
                )

    # =============================================================
    # MAIN VTON FUNCTION
    # =============================================================

    def generate_tryon(
        self,
        person_image_path: str,
        garment_image_path: str,
        garment_category: str = "upper_body",
        garment_description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate a virtual try-on result.

        Pipeline:

        Input validation
             ↓
        Category mapping
             ↓
        Person mask generation / cache
             ↓
        IDM-VTON inference
             ↓
        Post-processing
             ↓
        Success

        If IDM-VTON fails:

        IDM-VTON
             ↓
        CatVTON fallback
             ↓
        Post-processing
             ↓
        Success / Error
        """

        total_start = time.perf_counter()

        request_id = uuid.uuid4().hex[:12]

        logger.info(
            "[VTON] Starting request %s",
            request_id
        )

        errors = []

        try:
            # =====================================================
            # 1. VALIDATE FILES FIRST
            # =====================================================

            validation_error = self._validate_input_files(
                person_image_path,
                garment_image_path,
            )

            if validation_error:
                logger.error(
                    "[VTON] Validation failed: %s",
                    validation_error
                )

                return {
                    "success": False,
                    "error": validation_error,
                }

            # =====================================================
            # 2. CATEGORY CONFIGURATION
            # =====================================================

            cat_config = get_category_config(
                garment_category
            )

            vton_category = cat_config["vton_category"]
            req_category = cat_config["category"]

            logger.info(
                "[VTON] Request=%s | category=%s | "
                "VTON category=%s",
                request_id,
                req_category,
                vton_category,
            )

            # =====================================================
            # 4. LOAD PERSON + GARMENT IMAGES ONCE
            # =====================================================

            image_start = time.perf_counter()

            person_pil = self._load_rgb_image(
                person_image_path
            )

            garment_pil = self._load_rgb_image(
                garment_image_path
            )

            image_elapsed = (
                time.perf_counter() - image_start
            )

            logger.info(
                "[VTON] Images loaded in %.2f seconds | "
                "person=%s | garment=%s",
                image_elapsed,
                person_pil.size,
                garment_pil.size,
            )

            # =====================================================
            # 3. GARMENT DESCRIPTION & ATTRIBUTES
            # =====================================================

            garment_des, dress_length = self._build_enriched_garment_description(
                garment_description=garment_description,
                req_category=req_category,
                garment_pil=garment_pil
            )

            logger.info(
                "[VTON] Enriched garment prompt: '%s' | length=%s",
                garment_des,
                dress_length
            )

            # =====================================================
            # 5. PERSON MASK
            # =====================================================

            mask_start = time.perf_counter()

            mask_info = self._get_or_create_mask(
                person_image_path=person_image_path,
                category=req_category,
                dress_length=dress_length,
            )

            mask_elapsed = (
                time.perf_counter() - mask_start
            )

            rgba_mask_path = mask_info[
                "rgba_mask_path"
            ]

            mask_path = mask_info["mask_path"]

            parsed_filename = mask_info[
                "parsed_filename"
            ]

            mask_filename = mask_info[
                "mask_filename"
            ]

            logger.info(
                "[VTON] Mask processing completed in "
                "%.2f seconds | mask=%s",
                mask_elapsed,
                mask_filename,
            )

            # Load mask ONCE
            mask_pil = self._load_mask_image(
                mask_path
            )

            # =====================================================
            # 6. LOGGING
            # =====================================================

            logger.info(
                "[VTON] garment size=%s | "
                "mask size=%s | "
                "person size=%s",
                garment_pil.size,
                mask_pil.size,
                person_pil.size,
            )

            logger.info(
                "[VTON] fitting profile=%s | "
                "dress length=%s | "
                "garment aspect ratio=%.2f",
                req_category.upper(),
                (
                    "midi / full"
                    if req_category == "dress"
                    else "torso"
                ),
                garment_pil.width
                / max(1, garment_pil.height),
            )

            if req_category == "dress":

                logger.info(
                    "[VTON] Requested category: dress"
                )

                logger.info(
                    "[VTON] IDM-VTON category: %s",
                    vton_category
                )

                logger.info(
                    "[VTON] Mask: dress/full-body"
                )

                print("[VTON] Requested category: dress")
                print(f"[VTON] IDM-VTON category: {vton_category}")
                print("[VTON] Mask: dress/full-body")

            else:

                logger.info(
                    "[VTON] Requested category: top"
                )

                logger.info(
                    "[VTON] IDM-VTON category: %s",
                    vton_category
                )

                logger.info(
                    "[VTON] Mask: upper-body"
                )

                print("[VTON] Requested category: top")
                print(f"[VTON] IDM-VTON category: {vton_category}")
                print("[VTON] Mask: upper-body")

            logger.info(
                "[VTON] Generated Mask File: %s",
                mask_filename
            )

            logger.info(
                "[VTON] Parsed Visualization File: %s",
                parsed_filename
            )

            # =====================================================
            # 7. DEBUG ARTIFACTS & FULL LOGGING
            # =====================================================

            self._save_full_debug_folder(
                person_pil=person_pil,
                garment_pil=garment_pil,
                mask_pil=mask_pil,
                mask_info=mask_info,
                req_category=req_category,
                vton_category=vton_category,
            )

            # =====================================================
            # 8. IDM-VTON
            # =====================================================

            try:

                logger.info(
                    "[VTON] Attempting IDM-VTON..."
                )

                output_file = self._run_idm_vton(
                    person_image_path=person_image_path,
                    garment_image_path=garment_image_path,
                    rgba_mask_path=rgba_mask_path,
                    garment_description=garment_des,
                )

                # Process output
                result = self._process_model_output(
                    output_file=output_file,
                    person_pil=person_pil,
                    mask_pil=mask_pil,
                    mask_info=mask_info,
                    req_category=req_category,
                    model_name="IDM-VTON",
                    request_id=request_id,
                )

                total_elapsed = (
                    time.perf_counter()
                    - total_start
                )

                result["latency_seconds"] = round(
                    total_elapsed,
                    2
                )

                logger.info(
                    "[VTON] IDM-VTON successful | "
                    "total latency=%.2f seconds",
                    total_elapsed,
                )

                return result

            except Exception as e_idm:

                logger.exception(
                    "[IDM-VTON] Failed: %s",
                    e_idm
                )

                errors.append(
                    f"IDM-VTON error: {str(e_idm)}"
                )

            # =====================================================
            # 9. CATVTON FALLBACK
            # =====================================================

            try:

                logger.info(
                    "[VTON] IDM-VTON failed. "
                    "Attempting CatVTON fallback..."
                )

                cat_file = self._run_cat_vton(
                    person_image_path=person_image_path,
                    garment_image_path=garment_image_path,
                    rgba_mask_path=rgba_mask_path,
                    vton_category=vton_category,
                )

                result = self._process_model_output(
                    output_file=cat_file,
                    person_pil=person_pil,
                    mask_pil=mask_pil,
                    mask_info=mask_info,
                    req_category=req_category,
                    model_name="CatVTON",
                    request_id=request_id,
                )

                total_elapsed = (
                    time.perf_counter()
                    - total_start
                )

                result["latency_seconds"] = round(
                    total_elapsed,
                    2
                )

                logger.info(
                    "[VTON] CatVTON fallback successful | "
                    "total latency=%.2f seconds",
                    total_elapsed,
                )

                return result

            except Exception as e_cat:

                logger.exception(
                    "[CatVTON] Fallback failed: %s",
                    e_cat
                )

                errors.append(
                    f"CatVTON error: {str(e_cat)}"
                )

            # =====================================================
            # 10. BOTH MODELS FAILED
            # =====================================================

            combined_error = (
                " | ".join(errors)
                if errors
                else "Virtual Try-On AI model execution failed."
            )

            total_elapsed = (
                time.perf_counter()
                - total_start
            )

            logger.error(
                "[VTON] Request %s failed after %.2f seconds",
                request_id,
                total_elapsed,
            )

            return {
                "success": False,
                "error": combined_error,
                "latency_seconds": round(
                    total_elapsed,
                    2
                ),
            }

        # =========================================================
        # GLOBAL ERROR HANDLER
        # =========================================================

        except Exception as e:

            total_elapsed = (
                time.perf_counter()
                - total_start
            )

            logger.exception(
                "[VTON] Pipeline exception: %s",
                e
            )

            return {
                "success": False,
                "error": (
                    f"VTON service exception: "
                    f"{str(e)}"
                ),
                "latency_seconds": round(
                    total_elapsed,
                    2
                ),
            }

    # =============================================================
    # CACHE MANAGEMENT
    # =============================================================

    def clear_mask_cache(self):
        """
        Clear all cached person masks.
        """

        self.mask_cache.clear()

        logger.info(
            "[VTON] Person mask cache cleared."
        )

    def clear_model_clients(self):
        """
        Release client references.

        Useful if the application needs to recreate clients.
        """

        self.idm_client = None
        self.cat_client = None

        logger.info(
            "[VTON] Model clients cleared."
        )


# ================================================================
# GLOBAL SERVICE INSTANCE
# ================================================================

virtual_tryon = VirtualTryOnService(
    debug=False,
    idm_denoise_steps=30,
    cat_inference_steps=30,
    cat_guidance_scale=2.5,
    cache_masks=True,
)