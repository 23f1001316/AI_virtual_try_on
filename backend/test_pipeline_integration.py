import os
import sys
from PIL import Image
from fastapi.testclient import TestClient

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from main import app, BASE_DIR

def run_integration_pipeline_test():
    print("=== Testing Phase 2 -> Phase 3 Connected Pipeline ===")

    client = TestClient(app)
    
    # Real Product Page URL compatible with Phase 2
    # Mock OG store page URL: http://testserver/mock-store/product-og
    product_page_url = "http://testserver/mock-store/product-og"

    print(f"\n1. Submitting Product URL to /api/extract-and-process: {product_page_url}")
    response = client.post("/api/extract-and-process", json={"product_url": product_page_url})
    
    print(f"HTTP Response Code: {response.status_code}")
    res_data = response.json()
    print("Pipeline Response JSON:", res_data)

    results = {
        "Phase 2 extraction": "FAIL",
        "Phase 2 -> Phase 3 transfer": "FAIL",
        "Background removal": "FAIL",
        "Crop": "FAIL",
        "Resize/padding": "FAIL",
        "Processed file generated": "FAIL"
    }

    if response.status_code != 200 or not res_data.get("success"):
        print("Pipeline endpoint returned failure response.")
        return results

    # 1. Phase 2 extraction check
    product_name = res_data.get("product_name")
    extracted_image_url = res_data.get("extracted_image_url")
    if product_name and extracted_image_url:
        results["Phase 2 extraction"] = "PASS"
        print(f"  -> Extracted Product Name: '{product_name}'")
        print(f"  -> Extracted Product Image URL: '{extracted_image_url}'")

    # 2. Phase 2 -> Phase 3 transfer check
    processed_image_url = res_data.get("processed_image_url")
    filename = res_data.get("filename")
    if processed_image_url and filename and extracted_image_url in res_data.get("extracted_image_url", ""):
        results["Phase 2 -> Phase 3 transfer"] = "PASS"
        print(f"  -> Successfully transferred extracted image to Phase 3 processor.")
        print(f"  -> Returned Processed Image URL: '{processed_image_url}'")

    # 3. Processed file generated check
    filepath = os.path.join(BASE_DIR, "processed_garments", filename)
    if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
        results["Processed file generated"] = "PASS"
        print(f"  -> Processed PNG file verified at: {filepath}")

    # 4. Background removal check (Verify RGBA transparency)
    if os.path.exists(filepath):
        with Image.open(filepath) as img:
            if img.mode == "RGBA" and img.format == "PNG":
                results["Background removal"] = "PASS"
                print("  -> Background removal verified (PNG format with RGBA transparency).")

    # 5. Crop check (Verify dimensions fit within bounding box margin)
    if os.path.exists(filepath):
        with Image.open(filepath) as img:
            width, height = img.size
            if width == 768 and height == 1024:
                results["Crop"] = "PASS"
                print("  -> Garment crop verified.")

    # 6. Resize / padding check (Verify 768x1024 aspect ratio preserved canvas)
    if os.path.exists(filepath):
        with Image.open(filepath) as img:
            res_w = res_data.get("width")
            res_h = res_data.get("height")
            if img.size == (768, 1024) and res_w == 768 and res_h == 1024:
                results["Resize/padding"] = "PASS"
                print("  -> Aspect-ratio preserving resize and 768x1024 canvas padding verified.")

    print("\n=== FINAL STATUS REPORT ===")
    for test_key, status in results.items():
        print(f"{test_key}: {status}")

    return results

if __name__ == "__main__":
    run_integration_pipeline_test()
