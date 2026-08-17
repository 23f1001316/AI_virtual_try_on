import os
import io
import uuid
import logging
import shutil
from typing import Dict, Any, Optional
from PIL import Image

logger = logging.getLogger(__name__)

class VirtualTryOnService:
    """
    Modular Virtual Try-On (VTON) Generation Service.
    Integrates open-source pretrained VTON AI models (IDM-VTON / CatVTON)
    to perform neural garment transfer from garment image onto person photo.
    """
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(base_dir, "generated_tryons")
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        
        self.model_name = "IDM-VTON"

    def map_garment_category(self, category_prompt: Optional[str]) -> str:
        """
        Maps application category prompts to VTON model expected category labels.
        Labels: 'upper_body', 'lower_body', 'dress'
        """
        if not category_prompt or not isinstance(category_prompt, str):
            return "upper_body"

        cat_lower = category_prompt.lower().strip()
        if any(k in cat_lower for k in ["dress", "gown", "frock", "overall", "full"]):
            return "dress"
        if any(k in cat_lower for k in ["pant", "jeans", "trouser", "skirt", "short", "bottom", "lower"]):
            return "lower_body"
        
        return "upper_body"

    def generate_tryon(
        self,
        person_image_path: str,
        garment_image_path: str,
        garment_category: str = "upper_body",
        garment_description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Runs neural Virtual Try-On inference fusing person image and garment image.
        Uses pretrained IDM-VTON / CatVTON models via gradio_client.
        Saves output to generated_tryons/tryon_<uuid>.png.
        """
        if not os.path.exists(person_image_path):
            return {"success": False, "error": f"Person image path does not exist: {person_image_path}"}

        if not os.path.exists(garment_image_path):
            return {"success": False, "error": f"Garment image path does not exist: {garment_image_path}"}

        vton_category = self.map_garment_category(garment_category)
        garment_des = garment_description or f"a clean {vton_category.replace('_', ' ')}"

        logger.info(f"Starting VTON inference for category '{vton_category}'...")
        errors = []

        try:
            from gradio_client import Client, handle_file

            # 1. Try IDM-VTON Pretrained Diffusion Model Space
            try:
                logger.info("Connecting to yisol/IDM-VTON Space...")
                client = Client("yisol/IDM-VTON")
                result = client.predict(
                    dict={
                        "background": handle_file(person_image_path),
                        "layers": [],
                        "composite": None
                    },
                    garm_img=handle_file(garment_image_path),
                    garment_des=garment_des,
                    is_checked=True,
                    is_checked_crop=False,
                    denoise_steps=30,
                    seed=42,
                    api_name="/tryon"
                )

                output_file = None
                if isinstance(result, tuple) or isinstance(result, list):
                    output_file = result[0]
                elif isinstance(result, str):
                    output_file = result

                if output_file and os.path.exists(output_file):
                    filename = f"tryon_{uuid.uuid4().hex[:12]}.png"
                    target_filepath = os.path.join(self.output_dir, filename)
                    
                    # Copy and normalize image
                    img = Image.open(output_file).convert("RGB")
                    img.save(target_filepath, format="PNG")

                    return {
                        "success": True,
                        "processed_image_path": os.path.abspath(target_filepath),
                        "filename": filename,
                        "relative_path": os.path.join("generated_tryons", filename),
                        "model": "IDM-VTON",
                        "garment_category": vton_category
                    }
                else:
                    errors.append(f"IDM-VTON returned invalid output file: {result}")
            except Exception as e_idm:
                import traceback
                idm_tb = traceback.format_exc()
                print(f"[IDM-VTON Exception]: {e_idm}\n{idm_tb}")
                logger.error(f"IDM-VTON exception: {e_idm}\n{idm_tb}")
                errors.append(f"IDM-VTON error: {str(e_idm)}")

            # 2. Fallback to CatVTON Pretrained Model Space
            try:
                logger.info("Connecting to zhengchong/CatVTON Space...")
                client_cat = Client("zhengchong/CatVTON")
                cat_type = "upper" if vton_category == "upper_body" else ("lower" if vton_category == "lower_body" else "overall")
                
                cat_result = client_cat.predict(
                    person_image={
                        "background": handle_file(person_image_path),
                        "layers": [],
                        "composite": None
                    },
                    cloth_image=handle_file(garment_image_path),
                    cloth_type=cat_type,
                    num_inference_steps=30,
                    guidance_scale=2.5,
                    seed=42,
                    show_type="result only",
                    api_name="/submit_function"
                )

                cat_file = None
                if isinstance(cat_result, dict):
                    cat_file = cat_result.get("path")
                elif isinstance(cat_result, str):
                    cat_file = cat_result

                if cat_file and os.path.exists(cat_file):
                    filename = f"tryon_{uuid.uuid4().hex[:12]}.png"
                    target_filepath = os.path.join(self.output_dir, filename)
                    
                    img = Image.open(cat_file).convert("RGB")
                    img.save(target_filepath, format="PNG")

                    return {
                        "success": True,
                        "processed_image_path": os.path.abspath(target_filepath),
                        "filename": filename,
                        "relative_path": os.path.join("generated_tryons", filename),
                        "model": "CatVTON",
                        "garment_category": vton_category
                    }
                else:
                    errors.append(f"CatVTON returned invalid output file: {cat_result}")
            except Exception as e_cat:
                import traceback
                cat_tb = traceback.format_exc()
                print(f"[CatVTON Exception]: {e_cat}\n{cat_tb}")
                logger.error(f"CatVTON exception: {e_cat}\n{cat_tb}")
                errors.append(f"CatVTON error: {str(e_cat)}")

            combined_error = " | ".join(errors) if errors else "Virtual Try-On AI model execution failed."
            return {
                "success": False,
                "error": combined_error
            }

        except Exception as e:
            import traceback
            full_tb = traceback.format_exc()
            print(f"[VTON Pipeline Exception]: {e}\n{full_tb}")
            logger.error(f"Error in Virtual Try-On service: {e}\n{full_tb}")
            return {
                "success": False,
                "error": f"VTON service exception: {str(e)}"
            }

virtual_tryon = VirtualTryOnService()
