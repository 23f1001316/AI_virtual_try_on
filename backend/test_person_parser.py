import os
import sys
import unittest
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.person_parser import person_parser

class TestPersonParser(unittest.TestCase):

    def setUp(self):
        self.test_img_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "test_image.jpg")
        self.assertTrue(os.path.exists(self.test_img_path), "Test image missing!")

    def test_top_mask_generation(self):
        res = person_parser.parse_and_create_mask(self.test_img_path, category="top")
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("category"), "top")
        self.assertFalse(res.get("lower_body_replaced"))
        self.assertTrue(os.path.exists(res.get("mask_path")))
        self.assertTrue(os.path.exists(res.get("parsed_path")))

    def test_dress_mask_generation(self):
        res = person_parser.parse_and_create_mask(self.test_img_path, category="dress")
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("category"), "dress")
        self.assertTrue(res.get("lower_body_replaced")) # Pants/Jeans ARE replaced!
        self.assertTrue(os.path.exists(res.get("mask_path")))
        self.assertTrue(os.path.exists(res.get("parsed_path")))

        # Verify that dress mask pixel area is larger than top mask area (covers pants/jeans)
        top_res = person_parser.parse_and_create_mask(self.test_img_path, category="top")
        top_mask_img = Image.open(top_res["mask_path"]).convert("L")
        dress_mask_img = Image.open(res["mask_path"]).convert("L")

        top_px = sum(1 for p in top_mask_img.getdata() if p > 127)
        dress_px = sum(1 for p in dress_mask_img.getdata() if p > 127)

        self.assertGreater(dress_px, top_px, "Dress mask must cover larger area than top mask to replace pants/jeans!")

if __name__ == "__main__":
    unittest.main()
