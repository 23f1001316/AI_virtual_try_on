import os
import sys
import logging

# Ensure backend directory is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.garment_segmenter import GarmentSegmenterService

logging.basicConfig(level=logging.INFO)

print("=" * 60)
print("VERIFYING GARMENT SEGMENTER MODULE (GROUNDING DINO + SAM 2)")
print("=" * 60)

segmenter = GarmentSegmenterService()
status = segmenter.get_load_status()

print("\n--- MODEL LOAD VERIFICATION RESULTS ---")
gd_result = "PASS" if status["grounding_dino_loaded"] else "FAIL"
sam2_result = "PASS" if status["sam2_loaded"] else "FAIL"

print(f"Grounding DINO load: {gd_result}")
print(f"SAM 2 load: {sam2_result}")
print(f"GPU/CPU being used: {status['device'].upper()}")
print(f"Is Service Available: {status['is_available']}")
print("=" * 60)

if not status["grounding_dino_loaded"]:
    print("WARNING: Grounding DINO failed to load.")
if not status["sam2_loaded"]:
    print("WARNING: SAM 2 failed to load.")

assert status["grounding_dino_loaded"], "Grounding DINO must load successfully!"
assert status["sam2_loaded"], "SAM 2 must load successfully!"

print("\nALL SEGMENTATION MODEL CHECKS PASSED SUCCESSFULLY!")
