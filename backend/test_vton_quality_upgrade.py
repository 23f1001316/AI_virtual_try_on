import os
import sys
import unittest
import numpy as np
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.vton_config import get_category_config, TOP_CONFIG, DRESS_CONFIG
from services.garment_processor import garment_processor
from services.person_parser import person_parser
from services.virtual_tryon import virtual_tryon

class TestVTONQualityUpgrade(unittest.TestCase):

    def test_garment_attribute_extraction(self):
        """Test extraction of sleeve, neckline, dress length, patterns, and colors."""
        attrs_floral = garment_processor.extract_garment_attributes("Floral Print Red Summer Maxi Dress with V-Neck")
        self.assertEqual(attrs_floral["dress_length"], "maxi dress")
        self.assertEqual(attrs_floral["neckline"], "V-neckline")
        self.assertIn("floral print", attrs_floral["patterns"])
        self.assertIn("red", attrs_floral["colors"])

        attrs_top = garment_processor.extract_garment_attributes("Men's Blue Striped Long Sleeve Shirt with Collared Neck")
        self.assertEqual(attrs_top["sleeve_type"], "long sleeves")
        self.assertEqual(attrs_top["neckline"], "collared neckline")
        self.assertIn("striped pattern", attrs_top["patterns"])
        self.assertIn("blue", attrs_top["colors"])

    def test_enriched_prompt_building(self):
        """Test building enriched prompt in VirtualTryOnService."""
        prompt, dress_len = virtual_tryon._build_enriched_garment_description(
            "Floral Print Red Summer Maxi Dress with V-Neck", "dress"
        )
        self.assertIn("red", prompt)
        self.assertIn("floral print", prompt)
        self.assertIn("V-neckline", prompt)
        self.assertIn("maxi dress", prompt)
        self.assertEqual(dress_len, "maxi dress")

    def test_dynamic_dress_length_mask(self):
        """Test geometric mask generation for mini, midi, and maxi dress lengths."""
        img_size = (768, 1024)
        mask_mini = person_parser.generate_geometric_fallback_mask(img_size, category="dress", dress_length="mini dress")
        mask_maxi = person_parser.generate_geometric_fallback_mask(img_size, category="dress", dress_length="maxi dress")

        # Maxi dress mask should extend further down vertically than mini dress mask
        mini_bottom = np.argwhere(mask_mini > 127)[:, 0].max()
        maxi_bottom = np.argwhere(mask_maxi > 127)[:, 0].max()
        self.assertGreater(maxi_bottom, mini_bottom)

    def test_hand_skin_occlusion_protection(self):
        """Test that hand skin occlusion protection function executes cleanly."""
        dummy_person = Image.new("RGB", (300, 400), (220, 180, 150)) # skin tone image
        dummy_mask = np.ones((400, 300), dtype=np.uint8) * 255
        protected = person_parser.protect_hand_skin_occlusion(dummy_person, dummy_mask)
        self.assertEqual(protected.shape, dummy_mask.shape)

    def test_soft_feathered_compositing(self):
        """Test that _composite_output blends model output with person cleanly."""
        person = Image.new("RGB", (100, 100), (255, 255, 255))
        model_out = Image.new("RGB", (100, 100), (0, 0, 255))
        mask = Image.new("L", (100, 100), 0)
        for y in range(30, 70):
            for x in range(30, 70):
                mask.putpixel((x, y), 255)

        composited = virtual_tryon._composite_output(person, model_out, mask, req_category="dress")
        self.assertEqual(composited.size, (100, 100))

    def test_case_1_full_dress_replaces_shirt_and_pants(self):
        """TEST 1: Person wearing shirt + pants, Garment = full dress. Complete dress replaces shirt AND pants."""
        img_size = (768, 1024)
        mask = person_parser.generate_geometric_fallback_mask(img_size, category="dress", dress_length="midi dress")
        # Mask must cover upper body (y=260) AND lower body pants (y=700)
        self.assertGreater(mask[260, 384], 127, "Dress mask must cover upper body shirt region")
        self.assertGreater(mask[700, 384], 127, "Dress mask must cover lower body pants region")

    def test_case_2_midi_dress_no_visible_jeans(self):
        """TEST 2: Person wearing shirt + jeans, Garment = A-line midi dress. Continuous dress down to hem with no visible jeans."""
        img_size = (768, 1024)
        mask = person_parser.generate_geometric_fallback_mask(img_size, category="dress", dress_length="midi dress")
        # Mask must be solid across the entire waist-to-leg region without holes
        self.assertGreater(mask[500, 384], 127, "Waist region must be solid in dress mask")
        self.assertGreater(mask[800, 384], 127, "Pants/legs region must be solid in dress mask down to hem")

    def test_case_3_normal_top_preserves_pants(self):
        """TEST 3: Person wearing shirt + pants, Garment = normal top. Replaces shirt, preserves pants."""
        img_size = (768, 1024)
        mask = person_parser.generate_geometric_fallback_mask(img_size, category="top")
        # Top mask covers upper body (y=200) but leaves lower pants (y=700) unmasked (0)
        self.assertGreater(mask[250, 384], 127, "Top mask must cover upper body")
        self.assertEqual(mask[700, 384], 0, "Top mask must preserve lower body pants (mask=0)")

    def test_case_4_skirt_affects_lower_body_only(self):
        """TEST 4: Person wearing shirt + pants, Garment = skirt. Replaces pants, preserves upper body shirt."""
        img_size = (768, 1024)
        mask = person_parser.generate_geometric_fallback_mask(img_size, category="skirt")
        # Skirt mask leaves upper body (y=200) unmasked (0) but covers lower body (y=700)
        self.assertEqual(mask[200, 384], 0, "Skirt mask must preserve upper body shirt (mask=0)")
        self.assertGreater(mask[700, 384], 127, "Skirt mask must cover lower body pants/legs")

if __name__ == "__main__":
    unittest.main()
