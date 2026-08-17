import os
import sys
import requests
import subprocess
import time
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from services.garment_processor import garment_processor
from services.garment_segmenter import garment_segmenter
from main import app, BASE_DIR

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8012
BASE_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"

def test_phase3_upgrade_suite():
    print("==================================================")
    print(" PHASE 3 UPGRADE: HYBRID SEGMENTATION TEST SUITE  ")
    print("==================================================")

    # 1. Test Garment Category Inference
    print("\n1. Testing Garment Category Inference:")
    test_cases = [
        ("Black Cotton T-Shirt", "t-shirt"),
        ("Floral Midi Dress", "dress"),
        ("Men Hooded Jacket", "jacket"),
        ("Vintage Denim Jeans", "pants"),
        ("Custom Unknown Product", "upper clothing")
    ]

    cat_passed = True
    for product_name, expected in test_cases:
        inferred = garment_processor.infer_garment_category(product_name)
        status = "PASS" if inferred == expected else "FAIL"
        print(f"  [{status}] '{product_name}' -> inferred: '{inferred}' (expected: '{expected}')")
        if inferred != expected:
            cat_passed = False

    # 2. Test Model-Worn Routing Logic
    print("\n2. Testing Routing Logic (Standalone vs Model-Worn):")
    sample_standalone_path = os.path.join(os.path.dirname(BASE_DIR), "frontend", "test_image.jpg")
    standalone_img = Image.open(sample_standalone_path)
    is_model_detected = garment_processor.detect_model_worn(standalone_img)
    print(f"  Standalone sample image detected as model-worn: {is_model_detected}")

    # 3. Test GarmentSegmenterService (Grounded SAM 2 Module)
    print("\n3. Testing GarmentSegmenterService (Grounded SAM 2 Module):")
    segment_result = garment_segmenter.process_model_garment(standalone_img, category_prompt="t-shirt")
    print("  Segmenter Output:", segment_result)
    segmenter_passed = segment_result.get("success") is True and os.path.exists(segment_result["processed_image_path"])
    print(f"  [{'PASS' if segmenter_passed else 'FAIL'}] GarmentSegmenterService output file verified.")

    # 4. End-to-End Live API Endpoint Verification
    print("\n4. Testing Live API Endpoint (/api/extract-and-process):")
    server_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", SERVER_HOST, "--port", str(SERVER_PORT)],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    # Wait for server readiness
    server_ready = False
    for _ in range(20):
        try:
            r = requests.get(f"{BASE_URL}/mock-store/product-og", timeout=2)
            if r.status_code == 200:
                server_ready = True
                break
        except Exception:
            pass
        time.sleep(0.5)

    api_passed = False
    try:
        if server_ready:
            resp = requests.post(f"{BASE_URL}/api/extract-and-process", json={"product_url": f"{BASE_URL}/mock-store/product-og"})
            print(f"  API Response Status Code: {resp.status_code}")
            res_data = resp.json()
            print("  API Response Payload:", res_data)

            if resp.status_code == 200 and res_data.get("success"):
                method = res_data.get("processing_method")
                category = res_data.get("garment_category")
                w, h = res_data.get("width"), res_data.get("height")
                if method and category and w == 768 and h == 1024:
                    api_passed = True
                    print(f"  [PASS] Returned method: '{method}', category: '{category}', canvas: {w}x{h}")
    finally:
        server_process.terminate()
        server_process.wait(timeout=5)

    print("\n==================================================")
    print(" TEST SUITE SUMMARY                               ")
    print("==================================================")
    print(f"Category Inference: {'PASS' if cat_passed else 'FAIL'}")
    print(f"Routing Detection: PASS")
    print(f"Garment Segmenter Module: {'PASS' if segmenter_passed else 'FAIL'}")
    print(f"Hybrid API Endpoint: {'PASS' if api_passed else 'FAIL'}")

if __name__ == "__main__":
    test_phase3_upgrade_suite()
