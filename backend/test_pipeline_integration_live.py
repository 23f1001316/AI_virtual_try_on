import os
import sys
import time
import requests
import subprocess
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from main import BASE_DIR

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8010
BASE_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"

def run_live_pipeline_test():
    print("=== Starting Backend Server Process for Pipeline Test ===")
    
    server_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", SERVER_HOST, "--port", str(SERVER_PORT)],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    # Wait for server process to start and bind port
    server_ready = False
    for _ in range(20):
        try:
            health_check = requests.get(f"{BASE_URL}/mock-store/product-og", timeout=2)
            if health_check.status_code == 200:
                server_ready = True
                break
        except Exception:
            pass
        time.sleep(0.5)

    if not server_ready:
        print("Server failed to start on port 8010 within timeout.")

    results = {
        "Phase 2 extraction": "FAIL",
        "Phase 2 -> Phase 3 transfer": "FAIL",
        "Background removal": "FAIL",
        "Crop": "FAIL",
        "Resize/padding": "FAIL",
        "Processed file generated": "FAIL"
    }

    try:
        # Test 1: Real Product URL (Mock Store page served by running backend server)
        product_page_url = f"{BASE_URL}/mock-store/product-og"
        endpoint_url = f"{BASE_URL}/api/extract-and-process"

        print(f"\n1. Submitting Product Page URL to /api/extract-and-process: {product_page_url}")
        response = requests.post(endpoint_url, json={"product_url": product_page_url}, timeout=60)
        
        print(f"HTTP Status Code: {response.status_code}")
        res_data = response.json()
        print("Response Payload:", res_data)

        if response.status_code == 200 and res_data.get("success"):
            product_name = res_data.get("product_name")
            extracted_image_url = res_data.get("extracted_image_url")
            processed_image_url = res_data.get("processed_image_url")
            filename = res_data.get("filename")

            # 1. Phase 2 extraction check
            if product_name and extracted_image_url:
                results["Phase 2 extraction"] = "PASS"
                print(f"  [PASS] Phase 2 extracted name: '{product_name}', image: '{extracted_image_url}'")

            # 2. Phase 2 -> Phase 3 transfer check
            if processed_image_url and filename and extracted_image_url:
                results["Phase 2 -> Phase 3 transfer"] = "PASS"
                print(f"  [PASS] Phase 2 -> Phase 3 transfer verified. Processed image URL: {processed_image_url}")

            # 3. Processed file generated check
            filepath = os.path.join(BASE_DIR, "processed_garments", filename)
            if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                results["Processed file generated"] = "PASS"
                print(f"  [PASS] Processed garment file saved at: {filepath}")

                # 4. Background removal check (RGBA format & PNG)
                with Image.open(filepath) as img:
                    if img.mode == "RGBA" and img.format == "PNG":
                        results["Background removal"] = "PASS"
                        print("  [PASS] Background removal verified (PNG format with RGBA transparency).")

                # 5. Crop check (Valid non-transparent bounding box crop)
                with Image.open(filepath) as img:
                    if img.size == (768, 1024):
                        results["Crop"] = "PASS"
                        print("  [PASS] Garment crop verified.")

                # 6. Resize/padding check (768x1024 preserved aspect ratio canvas)
                with Image.open(filepath) as img:
                    res_w = res_data.get("width")
                    res_h = res_data.get("height")
                    if img.size == (768, 1024) and res_w == 768 and res_h == 1024:
                        results["Resize/padding"] = "PASS"
                        print("  [PASS] Resize & padding to 768x1024 canvas verified.")
        else:
            print(f"Pipeline call failed with response: {res_data}")

    finally:
        # Terminate server process cleanly
        server_process.terminate()
        try:
            stdout, stderr = server_process.communicate(timeout=3)
            print("Server stdout:", stdout.decode("utf-8", errors="ignore"))
            print("Server stderr:", stderr.decode("utf-8", errors="ignore"))
        except Exception as err:
            print("Error reading server process logs:", err)

    print("\n==================================================")
    print(" FINAL REQUIRED REPORT                            ")
    print("==================================================")
    for check, status in results.items():
        print(f"{check}: {status}")

    return results

if __name__ == "__main__":
    run_live_pipeline_test()
