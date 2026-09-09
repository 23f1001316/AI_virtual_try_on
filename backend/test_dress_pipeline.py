import os
import sys
import unittest
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.garment_processor import garment_processor
from services.virtual_tryon import virtual_tryon
from services.fittwin_service import fittwin_calculator
from models.fittwin_models import UserProfile

class TestDressPipeline(unittest.TestCase):

    def test_category_inference(self):
        """Test garment category inference from product titles."""
        # Top titles
        self.assertIn(garment_processor.infer_garment_category("Classic Cotton T-Shirt"), ["t-shirt", "top", "upper clothing"])
        self.assertIn(garment_processor.infer_garment_category("Casual Hoodie Sweatshirt"), ["hoodie", "top", "upper clothing"])

        # Dress titles
        self.assertEqual(garment_processor.infer_garment_category("Floral Summer Dress"), "dress")
        self.assertEqual(garment_processor.infer_garment_category("Silk Evening Gown"), "dress")
        self.assertEqual(garment_processor.infer_garment_category("Elegant Frock"), "dress")
        self.assertEqual(garment_processor.infer_garment_category("Boho Maxi Outfit"), "dress")

    def test_vton_category_mapping(self):
        """Test VTON category prompt mapping to model expected labels."""
        # Tops map to upper_body
        self.assertEqual(virtual_tryon.map_garment_category("top"), "upper_body")
        self.assertEqual(virtual_tryon.map_garment_category("t-shirt"), "upper_body")
        self.assertEqual(virtual_tryon.map_garment_category("shirt"), "upper_body")

        # Dresses map to dress
        self.assertEqual(virtual_tryon.map_garment_category("dress"), "dress")
        self.assertEqual(virtual_tryon.map_garment_category("maxi dress"), "dress")
        self.assertEqual(virtual_tryon.map_garment_category("evening gown"), "dress")

    def test_garment_processing_categories(self):
        """Test garment processing for both Tops and Dresses using local test image."""
        test_img_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "test_image.jpg")
        self.assertTrue(os.path.exists(test_img_path), "Test image missing!")

        # 1. Process as Top
        res_top = garment_processor.process_garment(test_img_path, garment_category="top")
        self.assertTrue(res_top.get("success"), f"Top processing failed: {res_top.get('error')}")
        self.assertEqual(res_top.get("garment_category"), "top")
        self.assertEqual(res_top.get("canvas_size"), (768, 1024))
        self.assertTrue(os.path.exists(res_top.get("processed_image_path")))

        # 2. Process as Dress
        res_dress = garment_processor.process_garment(test_img_path, garment_category="dress")
        self.assertTrue(res_dress.get("success"), f"Dress processing failed: {res_dress.get('error')}")
        self.assertEqual(res_dress.get("garment_category"), "dress")
        self.assertEqual(res_dress.get("canvas_size"), (768, 1024))
        self.assertTrue(os.path.exists(res_dress.get("processed_image_path")))

    def test_fittwin_dress_recommendation(self):
        """Test FitTwin size recommendation calculation for dress category."""
        user = UserProfile(height=168.0, chest=90.0, waist=72.0, hip=96.0, unit="cm", preferred_fit="Regular")
        size_chart = {
            "is_available": True,
            "sizes": [
                {
                    "size": "S",
                    "measurements": {
                        "chest": {"normalized_min": 84, "normalized_max": 88},
                        "waist": {"normalized_min": 66, "normalized_max": 70},
                        "hip": {"normalized_min": 90, "normalized_max": 94}
                    }
                },
                {
                    "size": "M",
                    "measurements": {
                        "chest": {"normalized_min": 88, "normalized_max": 94},
                        "waist": {"normalized_min": 70, "normalized_max": 76},
                        "hip": {"normalized_min": 94, "normalized_max": 100}
                    }
                },
                {
                    "size": "L",
                    "measurements": {
                        "chest": {"normalized_min": 94, "normalized_max": 100},
                        "waist": {"normalized_min": 76, "normalized_max": 82},
                        "hip": {"normalized_min": 100, "normalized_max": 106}
                    }
                }
            ]
        }

        # Recommendation for Top
        rec_top = fittwin_calculator.calculate_fit(user, size_chart, garment_category="top")
        self.assertTrue(rec_top.success)
        self.assertIsNotNone(rec_top.recommended_size)

        # Recommendation for Dress
        rec_dress = fittwin_calculator.calculate_fit(user, size_chart, garment_category="dress")
        self.assertTrue(rec_dress.success)
        self.assertIsNotNone(rec_dress.recommended_size)

if __name__ == "__main__":
    unittest.main()
