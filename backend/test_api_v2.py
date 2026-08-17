import requests

BASE_URL = "http://127.0.0.1:8000/api/extract-product"

def run_extraction_tests():
    print("--- Running Backend API Phase 2 Extraction Tests ---")

    # Test 1: Empty URL
    print("\nTest 1: Empty URL Validation")
    try:
        response = requests.post(BASE_URL, json={"url": "   "})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 1 failed: {e}")

    # Test 2: SSRF Safety block (Intranet IP)
    print("\nTest 2: SSRF Safety block (Intranet IP 192.168.1.10)")
    try:
        response = requests.post(BASE_URL, json={"url": "http://192.168.1.10/product"})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 2 failed: {e}")

    # Test 3: Mock OG Product Extraction
    print("\nTest 3: Mock OG Page Extraction")
    try:
        response = requests.post(BASE_URL, json={"url": "http://127.0.0.1:8000/mock-store/product-og"})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 3 failed: {e}")

    # Test 4: Mock JSON-LD Product Extraction
    print("\nTest 4: Mock JSON-LD Page Extraction")
    try:
        response = requests.post(BASE_URL, json={"url": "http://127.0.0.1:8000/mock-store/product-jsonld"})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 4 failed: {e}")

    # Test 5: Mock Custom Selector Product Extraction
    print("\nTest 5: Mock Custom Selector Page Extraction")
    try:
        response = requests.post(BASE_URL, json={"url": "http://127.0.0.1:8000/mock-store/product-custom"})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 5 failed: {e}")

    # Test 6: Unsplash Product Extraction (Live HTTP)
    print("\nTest 6: Live Unsplash Page Extraction")
    try:
        # Using a public unsplash image URL
        unsplash_url = "https://unsplash.com/photos/a-woman-in-a-pink-shirt-and-blue-jeans-Z19s79k4W4E"
        response = requests.post(BASE_URL, json={"url": unsplash_url})
        print(f"Status Code: {response.status_code}")
        print(f"Response Content: {response.json()}")
    except Exception as e:
        print(f"Test 6 failed: {e}")

if __name__ == "__main__":
    run_extraction_tests()
