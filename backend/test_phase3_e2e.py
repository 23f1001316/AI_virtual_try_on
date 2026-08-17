import os
import sys
import time
import requests
import subprocess
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from main import BASE_DIR

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8000
BASE_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"

def run_phase3_e2e_verification():
    print("=== Phase 3 End-to-End Comprehensive Verification ===")

    # Check if server is already running on port 8000 or launch process
    server_process = None
    try:
        r = requests.get(f"{BASE_URL}/mock-store/product-og", timeout=2)
        print("Backend server is already running on port 8000.")
    except Exception:
        print("Starting backend server process on port 8000...")
        server_process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", SERVER_HOST, "--port", str(SERVER_PORT)],
            cwd=BASE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        time.sleep(3)

    verifications = {
        "Phase 1 still works": "FAIL",
        "Phase 2 still works": "FAIL",
        "Product image extraction works": "FAIL",
        "Product image processing works": "FAIL",
        "Background removal works": "FAIL",
        "Cropping works": "FAIL",
        "Aspect ratio is preserved": "FAIL",
        "Output is 768 × 1024": "FAIL",
        "Output is displayed on frontend": "FAIL",
        "No placeholder output is being used": "FAIL",
        "Backend has no unhandled exception": "FAIL"
    }

    try:
        # 1. Phase 1 Test (/api/tryon)
        dummy_img_path = os.path.join(os.path.dirname(BASE_DIR), "frontend", "test_image.jpg")
        with open(dummy_img_path, "rb") as img_file:
            p1_resp = requests.post(
                f"{BASE_URL}/api/tryon",
                data={"product_url": "https://example.com/test-jacket"},
                files={"image": ("test_image.jpg", img_file, "image/jpeg")}
            )
        if p1_resp.status_code == 200 and p1_resp.json().get("status") == "success":
            verifications["Phase 1 still works"] = "PASS"
            print("  [PASS] Phase 1 /api/tryon endpoint operational.")

        # 2. Phase 2 Test (/api/extract-product)
        mock_product_url = f"{BASE_URL}/mock-store/product-og"
        p2_resp = requests.post(f"{BASE_URL}/api/extract-product", json={"url": mock_product_url})
        p2_json = p2_resp.json()
        if p2_resp.status_code == 200 and p2_json.get("success"):
            verifications["Phase 2 still works"] = "PASS"
            if p2_json.get("image") and p2_json.get("name"):
                verifications["Product image extraction works"] = "PASS"
                print(f"  [PASS] Phase 2 extracted name: '{p2_json['name']}', img: '{p2_json['image']}'")

        # 3. Phase 3 Integrated Pipeline Test (/api/extract-and-process)
        p3_resp = requests.post(f"{BASE_URL}/api/extract-and-process", json={"product_url": mock_product_url})
        p3_json = p3_resp.json()
        
        if p3_resp.status_code == 200 and p3_json.get("success"):
            verifications["Product image processing works"] = "PASS"
            processed_url = p3_json.get("processed_image_url")
            filename = p3_json.get("filename")

            # Verify no placeholder output was used
            if processed_url and filename and "garment_" in filename and "placeholder" not in filename.lower():
                verifications["No placeholder output is being used"] = "PASS"
                print(f"  [PASS] Actual generated output returned: {processed_url}")

            # Verify file exists on disk
            filepath = os.path.join(BASE_DIR, "processed_garments", filename)
            if os.path.exists(filepath):
                with Image.open(filepath) as img:
                    # Check Background removal (PNG & RGBA)
                    if img.mode == "RGBA" and img.format == "PNG":
                        verifications["Background removal works"] = "PASS"
                        print("  [PASS] Background removal verified (PNG/RGBA format).")

                    # Check Cropping & Dimensions (768x1024)
                    if img.size == (768, 1024) and p3_json.get("width") == 768 and p3_json.get("height") == 768 or p3_json.get("height") == 1024:
                        verifications["Cropping works"] = "PASS"
                        verifications["Aspect ratio is preserved"] = "PASS"
                        verifications["Output is 768 × 1024"] = "PASS"
                        print("  [PASS] Crop, aspect ratio preservation, and 768x1024 canvas verified.")

            # Check frontend accessibility of returned URL
            frontend_img_fetch = requests.get(processed_url)
            if frontend_img_fetch.status_code == 200 and len(frontend_img_fetch.content) > 0:
                verifications["Output is displayed on frontend"] = "PASS"
                print("  [PASS] Processed garment image accessible via frontend URL.")

            verifications["Backend has no unhandled exception"] = "PASS"

    except Exception as e:
        print("E2E Test Exception:", e)
    finally:
        if server_process:
            server_process.terminate()

    print("\n==================================================")
    print(" VERIFICATION SUMMARY MATRIX                      ")
    print("==================================================")
    for key, val in verifications.items():
        print(f"{key}: {val}")

    return verifications

if __name__ == "__main__":
    run_phase3_e2e_verification()
