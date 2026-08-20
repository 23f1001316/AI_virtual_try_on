import os
import sys
import unittest

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from models.fittwin_models import UserProfile

class TestFitTwinProfile(unittest.TestCase):
    def test_1_valid_profile_cm(self):
        """Test 1: Valid user profile in cm."""
        profile = UserProfile(
            height=175.0,
            chest=96.0,
            waist=80.0,
            shoulder=44.0,
            unit="cm",
            preferred_fit="Regular"
        )
        self.assertEqual(profile.height, 175.0)
        self.assertEqual(profile.chest, 96.0)
        self.assertEqual(profile.waist, 80.0)

        # Test normalization (cm stays cm)
        norm = profile.to_normalized_cm()
        self.assertEqual(norm.height, 175.0)
        self.assertEqual(norm.unit, "cm")
        print("[PASS] Test 1: Valid user profile in cm verified.")

    def test_2_valid_profile_inches_normalization(self):
        """Test 2: Valid user profile in inches and metric conversion to cm."""
        profile = UserProfile(
            height=69.0,   # ~175.26 cm
            chest=38.0,   # ~96.52 cm
            waist=31.5,   # ~80.01 cm
            unit="in",
            preferred_fit="Slim"
        )
        self.assertEqual(profile.unit, "in")
        
        # Test metric conversion
        norm = profile.to_normalized_cm()
        self.assertEqual(norm.unit, "cm")
        self.assertAlmostEqual(norm.height, 175.26, places=1)
        self.assertAlmostEqual(norm.chest, 96.52, places=1)
        self.assertAlmostEqual(norm.waist, 80.01, places=1)
        print("[PASS] Test 2: Valid user profile in inches correctly converted to cm.")

    def test_3_invalid_negative_or_zero_values(self):
        """Test 3: Invalid zero or negative measurement values."""
        with self.assertRaises(ValueError):
            UserProfile(height=-170, chest=96, waist=80)

        with self.assertRaises(ValueError):
            UserProfile(height=170, chest=0, waist=80)
        print("[PASS] Test 3: Zero or negative measurements rejected.")

    def test_4_out_of_range_values(self):
        """Test 4: Unrealistic out-of-range physical measurements."""
        with self.assertRaises(ValueError):
            UserProfile(height=350, chest=96, waist=80) # Height > 250cm

        with self.assertRaises(ValueError):
            UserProfile(height=170, chest=250, waist=80) # Chest > 200cm
        print("[PASS] Test 4: Out-of-range physical measurements rejected.")

    def test_5_optional_measurements(self):
        """Test 5: Optional measurements (shoulder, hip, sleeve_length) handling."""
        profile = UserProfile(
            height=180.0,
            chest=102.0,
            waist=86.0,
            shoulder=46.0,
            hip=98.0,
            sleeve_length=64.0,
            unit="cm",
            preferred_fit="Relaxed"
        )
        self.assertEqual(profile.shoulder, 46.0)
        self.assertEqual(profile.hip, 98.0)
        self.assertEqual(profile.sleeve_length, 64.0)
        self.assertEqual(profile.preferred_fit, "Relaxed")
        print("[PASS] Test 5: Optional measurements and fit preference handled correctly.")

if __name__ == "__main__":
    unittest.main()
