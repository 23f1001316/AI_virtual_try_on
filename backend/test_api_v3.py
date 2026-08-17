import os
import sys
import io
import requests
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from main import app, BASE_DIR

def run_v3_tests():
    client = TestClient(app)

    print("==================================================")
    print(" 1. VERIFYING EXISTING PHASE 1 & PHASE 2 ROUTES   ")
    print("==================================================")

    # Phase 1 verification
    test_img_path = os.path.join(os.path.dirname(BASE_DIR), "frontend", "test_image.jpg")
    with open(test_img_path, "rb") as f:
        p1_resp = client.post(
            "/api/tryon",
            data={"product_url": "https://example.com/item"},
            files={"image": ("test_image.jpg", f, "image/jpeg")}
        )
    print("Phase 1 /api/tryon response status:", p1_resp.status_code)
    assert p1_resp.status_code == 200, "Phase 1 route failed!"

    # Phase 2 verification
    p2_resp = client.post("/api/extract-product", json={"url": "https://httpbin.org/html"})
    print("Phase 2 /api/extract-product response status:", p2_resp.status_code)
    assert p2_resp.status_code in (200, 400), "Phase 2 route failed!"

    print("\n==================================================")
    print(" 2. VERIFYING PHASE 3 PART 1 (/process-garment)  ")
    print("==================================================")

    sample_product_image_url = "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?w=800&auto=format&fit=crop"
    payload = {"image_url": sample_product_image_url}

    print(f"Sending POST /process-garment with image_url...")
    response = client.post("/process-garment", json=payload)
    print(f"HTTP Status Code: {response.status_code}")
    res_data = response.json()
    print("Response payload:", res_data)

    results = {}

    # Check 1: Endpoint returns success
    check1 = (
        response.status_code == 200 and
        res_data.get("success") is True and
        "processed_image" in res_data
    )
    results["Check 1: Endpoint returns success"] = "PASS" if check1 else "FAIL"

    if not check1:
        print("Check 1 failed! Aborting remaining checks.")
        return results

    processed_url = res_data.get("processed_image")
    filename = os.path.basename(processed_url)
    expected_filepath = os.path.join(BASE_DIR, "processed_garments", filename)

    # Check 2: Output file actually exists
    check2 = os.path.exists(expected_filepath) and os.path.getsize(expected_filepath) > 0
    results["Check 2: Output file actually exists"] = "PASS" if check2 else "FAIL"

    # Check 3: Output file is a valid PNG
    check3 = False
    if check2:
        try:
            with Image.open(expected_filepath) as img:
                check3 = (img.format == "PNG" and img.mode == "RGBA")
        except Exception as e:
            print(f"Check 3 Exception: {e}")
            check3 = False
    results["Check 3: Output file is a valid PNG"] = "PASS" if check3 else "FAIL"

    # Check 4: Output dimensions are correct (768 x 1024)
    check4 = False
    if check2:
        try:
            with Image.open(expected_filepath) as img:
                w, h = img.size
                res_w = res_data.get("width")
                res_h = res_data.get("height")
                check4 = (w == 768 and h == 1024 and res_w == 768 and res_h == 1024)
        except Exception as e:
            print(f"Check 4 Exception: {e}")
            check4 = False
    results["Check 4: Output dimensions are correct"] = "PASS" if check4 else "FAIL"

    # Check 5: Processed image can actually be opened through the URL returned to the frontend
    check5 = False
    try:
        relative_url = f"/processed_garments/{filename}"
        img_resp = client.get(relative_url)
        if img_resp.status_code == 200:
            downloaded = Image.open(BytesIO(img_resp.content))
            downloaded.verify()
            check5 = True
        else:
            print("Failed to fetch image via static route, HTTP status:", img_resp.status_code)
    except Exception as e:
        print(f"Check 5 Exception: {e}")
        check5 = False
    results["Check 5: Processed image accessible through URL"] = "PASS" if check5 else "FAIL"

    print("\n==================================================")
    print(" VERIFICATION SUMMARY                             ")
    print("==================================================")
    for check_name, status in results.items():
        print(f"[{status}] {check_name}")

    all_passed = all(status == "PASS" for status in results.values())
    if all_passed:
        print("\nALL 5 CHECKS PASSED SUCCESSFULLY!")
    else:
        print("\nSOME CHECKS FAILED.")

    return results

if __name__ == "__main__":
    run_v3_tests()
