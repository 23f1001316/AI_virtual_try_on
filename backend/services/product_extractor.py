import socket
import re
from urllib.parse import urlparse
from extractors.metadata_extractor import MetadataExtractor
from extractors.specific_extractors import UnsplashExtractor, MockStoreExtractor

class ProductExtractorService:
    def __init__(self):
        self.metadata_extractor = MetadataExtractor()
        self.unsplash_extractor = UnsplashExtractor()
        self.mock_store_extractor = MockStoreExtractor()

    def is_safe_url(self, url: str) -> bool:
        """
        Validates URL and blocks SSRF / malicious inputs.
        Allows localhost/127.0.0.1 specifically for mock store testing.
        """
        if not url or not url.strip():
            return False
            
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            return False
            
        domain = parsed.hostname
        if not domain:
            return False
            
        # Basic domain format check
        if not re.match(r'^[a-zA-Z0-9.-]+$', domain):
            return False
            
        # Block internal network domains/IPs (except for localhost testing)
        # Check standard private IP ranges
        private_ip_patterns = [
            r'^10\.',
            r'^172\.(1[6-9]|2[0-9]|3[0-1])\.',
            r'^192\.168\.',
            r'^169\.254\.',
            r'^0\.',
            r'^224\.',
            r'^255\.'
        ]
        
        # Resolve hostname to check IP
        try:
            ip = socket.gethostbyname(domain)
            
            # Allow 127.0.0.1, localhost, or testserver specifically for testing,
            # but block other private networks to prevent generic SSRF.
            if domain in ('localhost', '127.0.0.1', 'testserver') or ip == '127.0.0.1':
                return True
                
            for pattern in private_ip_patterns:
                if re.match(pattern, ip):
                    return False
        except socket.gaierror:
            # If domain doesn't resolve, reject it unless it looks like localhost / testserver
            if domain not in ('localhost', '127.0.0.1', 'testserver'):
                return False
                
        return True

    def extract_product(self, url: str) -> dict:
        """
        Main routing function to parse URLs based on matching patterns.
        """
        if not self.is_safe_url(url):
            return {
                "success": False,
                "message": "Invalid, unsupported, or unsafe URL provided."
            }

        parsed_url = urlparse(url)
        domain = parsed_url.netloc.lower()

        # Route to specific extractors based on domain
        if "unsplash.com" in domain:
            extractor = self.unsplash_extractor
        elif "mock-store" in url or "127.0.0.1:8000/mock-store" in url or "localhost:8000/mock-store" in url:
            # First try custom mock selectors, fallback to general metadata
            result = self.mock_store_extractor.extract(url)
            if result.get("success"):
                return result
            extractor = self.metadata_extractor
        else:
            extractor = self.metadata_extractor

        try:
            result = extractor.extract(url)
            return result
        except Exception as e:
            print(f"ProductExtractorService Error parsing {url}: {e}")
            return {
                "success": False,
                "message": f"Extraction failed: {str(e)}"
            }
p_extractor = ProductExtractorService()
