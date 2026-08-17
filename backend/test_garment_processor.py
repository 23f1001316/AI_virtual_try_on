import os
import sys
from PIL import Image

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.garment_processor import garment_processor

def test_garment_processing():
    print("=== Testing Phase 3 Part 1 Garment Processor Service ===")

    # 1. Test local sample image (from frontend/test_image.jpg)
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local_image_path = os.path.join(base_dir, "frontend", "test_image.jpg")
    
    print(f"\n1. Testing local file processing: {local_image_path}")
    if os.path.exists(local_image_path):
        result_local = garment_processor.process_garment(local_image_path)
        print("Local Image Result:", result_local)
        if result_local.get("success"):
            saved_path = result_local["processed_image_path"]
            assert os.path.exists(saved_path), "Processed file does not exist!"
            img = Image.open(saved_path)
            assert img.size == (768, 1024), f"Expected size (768, 1024), got {img.size}"
            assert img.mode == "RGBA", f"Expected RGBA mode, got {img.mode}"
            print("Local Image Processing PASSED! Canvas size & RGBA mode verified.")
    else:
        print("Local test image not found, skipping local file test.")

    # 2. Test URL image download & processing (Unsplash real product image)
    real_product_url = "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?w=800&auto=format&fit=crop"
    print(f"\n2. Testing URL download & processing: {real_product_url}")
    result_url = garment_processor.process_garment(real_product_url)
    print("URL Image Result:", result_url)
    if result_url.get("success"):
        saved_path = result_url["processed_image_path"]
        assert os.path.exists(saved_path), "Processed file does not exist!"
        img = Image.open(saved_path)
        assert img.size == (768, 1024), f"Expected size (768, 1024), got {img.size}"
        assert img.mode == "RGBA", f"Expected RGBA mode, got {img.mode}"
        print("URL Image Processing PASSED! Canvas size & RGBA mode verified.")
    else:
        print("URL processing failed:", result_url.get("error"))

    # 3. Test Invalid Input Handling
    print("\n3. Testing error handling with invalid URL")
    result_invalid = garment_processor.process_garment("https://invalid-domain-that-does-not-exist-12345.com/nonexistent.jpg")
    print("Invalid Input Result:", result_invalid)
    assert result_invalid.get("success") is False, "Expected failure for invalid URL!"
    assert "error" in result_invalid, "Expected error key in response!"
    print("Error Handling Test PASSED!")

if __name__ == "__main__":
    test_garment_processing()
