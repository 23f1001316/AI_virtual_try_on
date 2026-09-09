import os
import sys
import unittest
import io
from contextlib import redirect_stdout

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.vton_config import TOP_CONFIG, DRESS_CONFIG, get_category_config
from services.virtual_tryon import virtual_tryon
from services.garment_processor import garment_processor

class TestCategoryConfigs(unittest.TestCase):

    def test_top_config_parameters(self):
        """Test TOP_CONFIG parameters and structure."""
        config = get_category_config("top")
        self.assertEqual(config["category"], "top")
        self.assertEqual(config["vton_category"], "upper_body")
        self.assertEqual(config["catvton_type"], "upper")
        self.assertEqual(config["segmentation_prompt"], "top")
        self.assertEqual(config["body_coverage"], "upper_body")
        self.assertEqual(config["canvas_positioning"], "center")
        self.assertIn("shoulders", config["focus_regions"])
        self.assertIn("chest", config["focus_regions"])
        self.assertIn("torso", config["focus_regions"])

    def test_dress_config_parameters(self):
        """Test DRESS_CONFIG parameters and structure."""
        config = get_category_config("dress")
        self.assertEqual(config["category"], "dress")
        self.assertEqual(config["vton_category"], "dresses")
        self.assertEqual(config["catvton_type"], "overall")
        self.assertEqual(config["segmentation_prompt"], "dress")
        self.assertEqual(config["body_coverage"], "full_body")
        self.assertEqual(config["canvas_positioning"], "top_anchor")
        self.assertIn("shoulders", config["focus_regions"])
        self.assertIn("bust", config["focus_regions"])
        self.assertIn("waist", config["focus_regions"])
        self.assertIn("hips", config["focus_regions"])
        self.assertIn("dress length", config["focus_regions"])

    def test_category_synonyms(self):
        """Test synonyms mapping to TOP_CONFIG or DRESS_CONFIG."""
        # Top synonyms
        self.assertEqual(get_category_config("t-shirt")["category"], "top")
        self.assertEqual(get_category_config("shirt")["category"], "top")
        self.assertEqual(get_category_config("upper_body")["category"], "top")

        # Dress synonyms
        self.assertEqual(get_category_config("frock")["category"], "dress")
        self.assertEqual(get_category_config("gown")["category"], "dress")
        self.assertEqual(get_category_config("maxi dress")["category"], "dress")

    def test_vton_service_category_mapping(self):
        """Test VirtualTryOnService uses get_category_config."""
        self.assertEqual(virtual_tryon.map_garment_category("top"), "upper_body")
        self.assertEqual(virtual_tryon.map_garment_category("dress"), "dresses")
        self.assertEqual(virtual_tryon.map_garment_category("frock"), "dresses")

    def test_backend_vton_category_logging(self):
        """Test that explicit '[VTON] Requested category: dress' and '[VTON] Mask: dress/full-body' are logged."""
        from PIL import Image
        temp_p = os.path.join(os.path.dirname(__file__), "temp_test_p.png")
        temp_g = os.path.join(os.path.dirname(__file__), "temp_test_g.png")
        Image.new("RGB", (768, 1024), (200, 200, 200)).save(temp_p)
        Image.new("RGB", (768, 1024), (200, 200, 200)).save(temp_g)

        try:
            f_top = io.StringIO()
            with redirect_stdout(f_top):
                try:
                    virtual_tryon.generate_tryon(
                        person_image_path=temp_p,
                        garment_image_path=temp_g,
                        garment_category="top"
                    )
                except Exception:
                    pass
            output_top = f_top.getvalue()
            self.assertIn("[VTON] Requested category: top", output_top)
            self.assertIn("[VTON] Mask: upper-body", output_top)

            f_dress = io.StringIO()
            with redirect_stdout(f_dress):
                try:
                    virtual_tryon.generate_tryon(
                        person_image_path=temp_p,
                        garment_image_path=temp_g,
                        garment_category="dress"
                    )
                except Exception:
                    pass
            output_dress = f_dress.getvalue()
            self.assertIn("[VTON] Requested category: dress", output_dress)
            self.assertIn("[VTON] Mask: dress/full-body", output_dress)
        finally:
            if os.path.exists(temp_p): os.remove(temp_p)
            if os.path.exists(temp_g): os.remove(temp_g)

if __name__ == "__main__":
    unittest.main()
