import os
import sys
import unittest

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from models.fittwin_models import UserProfile
from services.fittwin_service import FitTwinCalculatorService

class TestFitTwinCalculator(unittest.TestCase):
    def setUp(self):
        self.calculator = FitTwinCalculatorService()

        # Synthetic Test Fixtures (Clearly Labeled)
        self.synthetic_size_chart_inches = {
            "is_available": True,
            "original_unit": "in",
            "normalized_unit": "cm",
            "garment_category": "Oxford Shirt",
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
                },
                {
                    "size": "L",
                    "measurements": {
                        "chest": {"normalized_min": 102.00, "normalized_max": 107.00},
                        "waist": {"normalized_min": 87.00, "normalized_max": 92.00}
                    }
                }
            ]
        }

    def test_1_clearly_suitable_size(self):
        """Test 1: Clearly suitable size matching user measurements (Synthetic fixture)."""
        user = UserProfile(height=175, chest=96, waist=81, preferred_fit="Regular", unit="cm")
        res = self.calculator.calculate_fit(user, self.synthetic_size_chart_inches, garment_category="shirt")
        
        self.assertTrue(res.success)
        self.assertTrue(res.is_chart_available)
        self.assertEqual(res.recommended_size, "M")
        self.assertIn("M", res.reason)
        self.assertEqual(res.dimension_results["chest"].classification, "Likely Fit")
        self.assertEqual(res.dimension_results["waist"].classification, "Likely Fit")
        print("[PASS] Test 1: Clearly suitable size M recommended.")

    def test_2_clearly_small_size(self):
        """Test 2: User measurements exceed all available size options (Synthetic fixture)."""
        user = UserProfile(height=190, chest=130, waist=115, preferred_fit="Regular", unit="cm")
        res = self.calculator.calculate_fit(user, self.synthetic_size_chart_inches, garment_category="shirt")

        self.assertTrue(res.success)
        self.assertIsNone(res.recommended_size)
        self.assertEqual(res.fit_status, "NO_SUITABLE_SIZE")
        self.assertIn("Unable to confidently recommend", res.reason)
        print("[PASS] Test 2: Clearly small size safely returns NO_SUITABLE_SIZE.")

    def test_3_clearly_large_size(self):
        """Test 3: User measurement is smaller than smallest size option (Synthetic fixture)."""
        user = UserProfile(height=150, chest=70, waist=58, preferred_fit="Slim", unit="cm")
        res = self.calculator.calculate_fit(user, self.synthetic_size_chart_inches, garment_category="shirt")

        self.assertTrue(res.success)
        # Should evaluate smallest size S as Loose for user 70cm chest vs 86cm target min
        self.assertEqual(res.dimension_results["chest"].classification, "Likely Loose")
        print("[PASS] Test 3: Clearly large size candidate evaluated with Likely Loose classification.")

    def test_4_multiple_candidate_sizes(self):
        """Test 4: Candidate size ranking among S, M, L options (Synthetic fixture)."""
        user = UserProfile(height=180, chest=104, waist=89, preferred_fit="Regular", unit="cm")
        res = self.calculator.calculate_fit(user, self.synthetic_size_chart_inches, garment_category="shirt")

        self.assertTrue(res.success)
        self.assertEqual(res.recommended_size, "L")
        self.assertGreaterEqual(res.confidence_score, 0.75)
        print("[PASS] Test 4: Multiple candidate sizes ranked correctly (Size L selected).")

    def test_5_missing_measurement(self):
        """Test 5: User omits optional shoulder and hip measurements (Synthetic fixture)."""
        user = UserProfile(height=175, chest=96, waist=81, shoulder=None, hip=None, preferred_fit="Regular", unit="cm")
        res = self.calculator.calculate_fit(user, self.synthetic_size_chart_inches, garment_category="shirt")

        self.assertTrue(res.success)
        self.assertEqual(res.recommended_size, "M")
        self.assertNotIn("shoulder", res.dimension_results)
        print("[PASS] Test 5: Missing optional measurements evaluated as absent without failing.")

    def test_6_missing_size_chart(self):
        """Test 6: Size chart is missing or unextractable (Synthetic fixture)."""
        user = UserProfile(height=175, chest=96, waist=81, preferred_fit="Regular", unit="cm")
        missing_chart = {"is_available": False, "message": "Size chart unavailable", "sizes": []}

        res = self.calculator.calculate_fit(user, missing_chart, garment_category="shirt")

        self.assertTrue(res.success)
        self.assertFalse(res.is_chart_available)
        self.assertIsNone(res.recommended_size)
        self.assertEqual(res.fit_status, "SIZE_CHART_UNAVAILABLE")
        self.assertIn("Size chart unavailable", res.reason)
        self.assertIn("Size chart unavailable for this product.", res.data_quality_warnings)
        print("[PASS] Test 6: Missing size chart safely returns fallback without fabricating values.")

    def test_7_incomplete_size_chart(self):
        """Test 7: Size chart contains only Size and Chest (Synthetic fixture)."""
        user = UserProfile(height=175, chest=96, waist=81, preferred_fit="Regular", unit="cm")
        incomplete_chart = {
            "is_available": True,
            "original_unit": "cm",
            "normalized_unit": "cm",
            "sizes": [
                {"size": "S", "measurements": {"chest": {"normalized_min": 85, "normalized_max": 90}}},
                {"size": "M", "measurements": {"chest": {"normalized_min": 94, "normalized_max": 99}}}
            ]
        }

        res = self.calculator.calculate_fit(user, incomplete_chart, garment_category="top")

        self.assertTrue(res.success)
        self.assertEqual(res.recommended_size, "M")
        self.assertIn("chest", res.dimension_results)
        self.assertEqual(res.dimension_results["waist"].classification, "Not Available in Chart")
        print("[PASS] Test 7: Incomplete size chart evaluated on available dimensions.")

    def test_8_invalid_user_measurement(self):
        """Test 8: Invalid user input rejected at Pydantic level."""
        with self.assertRaises(ValueError):
            UserProfile(height=-10, chest=96, waist=81)
        print("[PASS] Test 8: Invalid user measurement rejected with validation error.")

    def test_9_ambiguous_measurement_semantics(self):
        """Test 9: Size chart with unknown original unit flags data quality warning."""
        user = UserProfile(height=175, chest=96, waist=81, preferred_fit="Regular", unit="cm")
        ambiguous_chart = {
            "is_available": True,
            "original_unit": "unknown",
            "normalized_unit": "unknown",
            "sizes": [
                {"size": "M", "measurements": {"chest": {"normalized_min": 94, "normalized_max": 99}}}
            ]
        }

        res = self.calculator.calculate_fit(user, ambiguous_chart, garment_category="top")

        self.assertTrue(res.success)
        self.assertTrue(any("unverified" in w for w in res.data_quality_warnings))
        print("[PASS] Test 9: Ambiguous unit flags data quality warning in response.")

if __name__ == "__main__":
    unittest.main()
