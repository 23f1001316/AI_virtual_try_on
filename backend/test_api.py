import requests
import os

BASE_URL = "http://127.0.0.1:8000/api/tryon"
DUMMY_IMAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "test_image.jpg")

def run_tests():
    print("--- Running Backend API Verification Tests ---")
    
    # Check if dummy image exists
    if not os.path.exists(DUMMY_IMAGE):
        print(f"Error: Test image not found at {DUMMY_IMAGE}")
        return

    # Test 1: Empty Product URL
    print("\nTest 1: Empty Product URL Validation")
    try:
        with open(DUMMY_IMAGE, "rb") as img:
            files = {"image": img}
            data = {"product_url": "   "}
            response = requests.post(BASE_URL, data=data, files=files)
            print(f"Status Code: {response.status_code}")
            print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 1 failed to send request: {e}")

    # Test 2: Missing Image Upload
    print("\nTest 2: Missing Image Validation")
    try:
        data = {"product_url": "https://example.com/product"}
        response = requests.post(BASE_URL, data=data)
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 2 failed to send request: {e}")

    # Test 3: Unsupported File Extension
    print("\nTest 3: Unsupported File Extension Validation")
    try:
        # Create a temp text file
        temp_text_path = "test_txt.txt"
        with open(temp_text_path, "w") as f:
            f.write("dummy text content")
            
        with open(temp_text_path, "rb") as text_file:
            files = {"image": ("test_txt.txt", text_file, "text/plain")}
            data = {"product_url": "https://example.com/product"}
            response = requests.post(BASE_URL, data=data, files=files)
            print(f"Status Code: {response.status_code}")
            print(f"Response Content: {response.json()}")
            
        os.remove(temp_text_path)
    except Exception as e:
        print(f"Test 3 failed to send request: {e}")

    # Test 4: Valid Request
    print("\nTest 4: Valid Request Submission")
    try:
        with open(DUMMY_IMAGE, "rb") as img:
            files = {"image": ("test_image.jpg", img, "image/jpeg")}
            data = {"product_url": "https://example.com/product/blue-shirt"}
            response = requests.post(BASE_URL, data=data, files=files)
            print(f"Status Code: {response.status_code}")
            print(f"Response Content: {response.json()}")
            
            # Verify image is saved in backend/temp_uploads/
            temp_uploads_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp_uploads")
            saved_file = os.path.join(temp_uploads_dir, "user_test_image.jpg")
            if os.path.exists(saved_file):
                print(f"Success: Image was successfully saved at {saved_file}")
            else:
                print("Error: Image was NOT saved in temp_uploads!")
    except Exception as e:
        print(f"Test 4 failed to send request: {e}")

if __name__ == "__main__":
    run_tests()
