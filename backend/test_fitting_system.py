import os
import sys
import unittest
import io
from contextlib import redirect_stdout
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.vton_config import get_fitting_config, TOP_CONFIG, DRESS_CONFIG, FITTING_CONFIG
from services.fittwin_service import fittwin_calculator
from services.garment_processor import garment_processor
from services.person_processor import person_processor
from services.virtual_tryon import virtual_tryon
from models.fittwin_models import UserProfile

class TestFittingSystem(unittest.TestCase):

    def test_top_fitting_config_structure(self):
        """Test TOP / T-Shirt fitting configuration parameters."""
        config = get_fitting_config("top")
        self.assertEqual(config["category"], "top")
        self.assertEqual(config["target_body_region"], "upper_body")
        self.assertEqual(config["canvas_positioning"], "center")
        self.assertEqual(config["max_vertical_stretch_ratio"], 0.65)
        self.assertTrue("bust" in config["fitting_dimensions"] or "chest" in config["fitting_dimensions"])
        self.assertIn("waist", config["fitting_dimensions"])
        self.assertTrue("across_shoulder" in config["fitting_dimensions"] or "shoulder" in config["fitting_dimensions"])
        self.assertEqual(config["attribute_weights"].get("bust", config["attribute_weights"].get("chest")), 0.45)
        self.assertEqual(config["attribute_weights"].get("across_shoulder", config["attribute_weights"].get("shoulder")), 0.25)
        self.assertEqual(config["attribute_weights"]["waist"], 0.15)

    def test_dress_fitting_config_structure(self):
        """Test DRESS fitting configuration parameters."""
        config = get_fitting_config("dress")
        self.assertEqual(config["category"], "dress")
        self.assertEqual(config["target_body_region"], "full_body")
        self.assertEqual(config["canvas_positioning"], "top_anchor")
        self.assertEqual(config["max_vertical_stretch_ratio"], 0.98)
        self.assertTrue("bust" in config["fitting_dimensions"] or "chest" in config["fitting_dimensions"])
        self.assertIn("waist", config["fitting_dimensions"])
        self.assertTrue("hips" in config["fitting_dimensions"] or "hip" in config["fitting_dimensions"])
        self.assertTrue("front_length" in config["fitting_dimensions"] or "dress_length" in config["fitting_dimensions"])
        self.assertEqual(config["attribute_weights"].get("bust", config["attribute_weights"].get("chest")), 0.30)
        self.assertEqual(config["attribute_weights"]["waist"], 0.30)
        self.assertEqual(config["attribute_weights"].get("hips", config["attribute_weights"].get("hip")), 0.25)

    def test_config_change_on_category_switch(self):
        """Verify that changing category actually changes the fitting configuration."""
        top_cfg = get_fitting_config("top")
        dress_cfg = get_fitting_config("dress")

        self.assertNotEqual(top_cfg["category"], dress_cfg["category"])
        self.assertNotEqual(top_cfg["target_body_region"], dress_cfg["target_body_region"])
        self.assertNotEqual(top_cfg["canvas_positioning"], dress_cfg["canvas_positioning"])
        self.assertNotEqual(top_cfg["max_vertical_stretch_ratio"], dress_cfg["max_vertical_stretch_ratio"])
        self.assertNotEqual(top_cfg["attribute_weights"], dress_cfg["attribute_weights"])

    def test_fitting_fallback_logging_omitted_measurements(self):
        """Test robust fallback logging when required measurements are omitted in user profile."""
        # User profile missing shoulder & hip
        partial_user = UserProfile(height=170.0, chest=92.0, waist=76.0, unit="cm")
        dummy_chart = {
            "is_available": True,
            "sizes": [
                {
                    "size": "M",
                    "measurements": {
                        "chest": {"normalized_min": 88, "normalized_max": 96},
                        "waist": {"normalized_min": 72, "normalized_max": 80},
                        "hip": {"normalized_min": 92, "normalized_max": 100}
                    }
                }
            ]
        }

        res_top = fittwin_calculator.calculate_fit(partial_user, dummy_chart, garment_category="top")
        res_dress = fittwin_calculator.calculate_fit(partial_user, dummy_chart, garment_category="dress")

        # Check fit recommendations ran cleanly
        self.assertTrue(res_top.success)
        self.assertTrue(res_dress.success)
        self.assertEqual(res_top.recommended_size, "M")
        self.assertEqual(res_dress.recommended_size, "M")

    def test_person_crop_fallback_robustness(self):
        """Test person cropping robustness when bounding box is missing or invalid."""
        test_img = Image.new("RGB", (400, 600), color=(240, 240, 240))

        # Test missing box
        crop_no_box = person_processor.crop_person_with_margin(test_img, box=None)
        # Test invalid box
        crop_invalid_box = person_processor.crop_person_with_margin(test_img, box=[200, 300, 100, 200])

        self.assertEqual(crop_no_box.size, (400, 600))
        self.assertEqual(crop_invalid_box.size, (400, 600))

    def test_garment_resize_and_pad_resolution_variances(self):
        """Test garment resize_and_pad across different category fitting configs and resolutions."""
        # Standard 500x500 image
        small_img = Image.new("RGBA", (500, 500), color=(255, 0, 0, 255))
        # High resolution 2000x3000 image
        hi_res_img = Image.new("RGBA", (2000, 3000), color=(0, 255, 0, 255))

        # 1. Process Top
        canvas_top = garment_processor.resize_and_pad(small_img, target_size=(768, 1024), garment_category="top")
        self.assertEqual(canvas_top.size, (768, 1024))

        # 2. Process Dress
        canvas_dress = garment_processor.resize_and_pad(hi_res_img, target_size=(768, 1024), garment_category="dress")
        self.assertEqual(canvas_dress.size, (768, 1024))

    def test_varied_body_sizes(self):
        """Test size recommendation calculations for different body profiles (Slim, Regular, Plus)."""
        chart = {
            "is_available": True,
            "sizes": [
                {"size": "S", "measurements": {"chest": {"normalized_min": 80, "normalized_max": 86}, "waist": {"normalized_min": 64, "normalized_max": 70}, "hip": {"normalized_min": 88, "normalized_max": 94}}},
                {"size": "M", "measurements": {"chest": {"normalized_min": 88, "normalized_max": 94}, "waist": {"normalized_min": 72, "normalized_max": 78}, "hip": {"normalized_min": 96, "normalized_max": 102}}},
                {"size": "L", "measurements": {"chest": {"normalized_min": 96, "normalized_max": 104}, "waist": {"normalized_min": 80, "normalized_max": 88}, "hip": {"normalized_min": 104, "normalized_max": 112}}}
            ]
        }

        user_s = UserProfile(height=160.0, chest=83.0, waist=66.0, hip=90.0, unit="cm")
        user_m = UserProfile(height=170.0, chest=90.0, waist=74.0, hip=98.0, unit="cm")
        user_l = UserProfile(height=175.0, chest=100.0, waist=84.0, hip=108.0, unit="cm")

        # Top recommendations
        self.assertEqual(fittwin_calculator.calculate_fit(user_s, chart, "top").recommended_size, "S")
        self.assertEqual(fittwin_calculator.calculate_fit(user_m, chart, "top").recommended_size, "M")
        self.assertEqual(fittwin_calculator.calculate_fit(user_l, chart, "top").recommended_size, "L")

        # Dress recommendations
        self.assertEqual(fittwin_calculator.calculate_fit(user_s, chart, "dress").recommended_size, "S")
        self.assertEqual(fittwin_calculator.calculate_fit(user_m, chart, "dress").recommended_size, "M")
        self.assertEqual(fittwin_calculator.calculate_fit(user_l, chart, "dress").recommended_size, "L")

if __name__ == "__main__":
    unittest.main()
