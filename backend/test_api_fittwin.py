import os
import sys
import unittest

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from models.fittwin_models import UserProfile
from services.fittwin_service import fittwin_calculator

class TestFitTwinAPIIntegration(unittest.TestCase):
    def setUp(self):
        # Synthetic test fixtures (clearly labeled)
        self.mock_product_url = "http://127.0.0.1:8000/mock-store/product-sizechart"
        self.mock_no_chart_url = "http://127.0.0.1:8000/mock-store/product-og"

        self.valid_user_profile = {
            "height": 175.0,
            "chest": 96.0,
            "waist": 81.0,
            "shoulder": 44.0,
            "unit": "cm",
            "preferred_fit": "Regular"
        }

        self.synthetic_size_chart = {
            "is_available": True,
            "original_unit": "in",
            "normalized_unit": "cm",
            "sizes": [
                {
                    "size": "S",
                    "measurements": {
                        "chest": {"normalized_min": 86.36, "normalized_max": 91.44},
                        "waist": {"normalized_min": 71.12, "normalized_max": 76.20}
                    }
                },
                {
                    "size": "M",
                    "measurements": {
                        "chest": {"normalized_min": 94.00, "normalized_max": 99.00},
                        "waist": {"normalized_min": 79.00, "normalized_max": 84.00}
                    }
                }
            ]
        }

    def test_1_successful_recommendation_flow(self):
        """Test 1: Successful recommendation computation with valid profile and size chart."""
        profile = UserProfile(**self.valid_user_profile)
        res = fittwin_calculator.calculate_fit(profile, self.synthetic_size_chart, garment_category="shirt")
        
        self.assertTrue(res.success)
        self.assertTrue(res.is_chart_available)
        self.assertEqual(res.recommended_size, "M")
        self.assertGreaterEqual(res.confidence_score, 0.8)
        self.assertIn("chest", res.dimension_results)
        self.assertIn("waist", res.dimension_results)
        print("[PASS] Test 1: Successful recommendation flow verified.")

    def test_2_missing_size_chart_handling(self):
        """Test 2: API logic with missing size chart returns clear fallback message."""
        profile = UserProfile(**self.valid_user_profile)
        no_chart = {"is_available": False, "message": "Size chart unavailable", "sizes": []}
        
        res = fittwin_calculator.calculate_fit(profile, no_chart, garment_category="shirt")
        
        self.assertTrue(res.success)
        self.assertFalse(res.is_chart_available)
        self.assertIsNone(res.recommended_size)
        self.assertEqual(res.fit_status, "SIZE_CHART_UNAVAILABLE")
        self.assertIn("Size chart unavailable for this product.", res.data_quality_warnings)
        print("[PASS] Test 2: Missing size chart handling verified.")

    def test_3_missing_user_profile_fields(self):
        """Test 3: Missing required user profile measurements raises validation error."""
        with self.assertRaises(ValueError):
            # Missing waist
            UserProfile(height=175.0, chest=96.0, waist=None)
        print("[PASS] Test 3: Missing required profile measurement raises validation error.")

    def test_4_invalid_measurements(self):
        """Test 4: Invalid negative or out-of-range measurements raise validation error."""
        with self.assertRaises(ValueError):
            UserProfile(height=175.0, chest=-96.0, waist=81.0)

        with self.assertRaises(ValueError):
            UserProfile(height=300.0, chest=96.0, waist=81.0)
        print("[PASS] Test 4: Invalid measurements safely rejected.")

    def test_5_incomplete_size_chart(self):
        """Test 5: Incomplete size chart calculates fit on available dimensions."""
        profile = UserProfile(**self.valid_user_profile)
        incomplete_chart = {
            "is_available": True,
            "original_unit": "cm",
            "normalized_unit": "cm",
            "sizes": [
                {"size": "M", "measurements": {"chest": {"normalized_min": 94, "normalized_max": 99}}}
            ]
        }

        res = fittwin_calculator.calculate_fit(profile, incomplete_chart, garment_category="shirt")
        self.assertTrue(res.success)
        self.assertEqual(res.recommended_size, "M")
        self.assertIn("chest", res.dimension_results)
        self.assertEqual(res.dimension_results["waist"].classification, "Unknown")
        print("[PASS] Test 5: Incomplete size chart evaluated on available dimensions.")

if __name__ == "__main__":
    unittest.main()
