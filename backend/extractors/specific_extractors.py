from urllib.parse import urlparse
from extractors.base_extractor import BaseExtractor
from extractors.size_chart_extractor import size_chart_extractor
from bs4 import BeautifulSoup

class UnsplashExtractor(BaseExtractor):
    """
    Specific extractor for Unsplash photo pages.
    Extracts cleaner photo name/credit and gets the source image URL.
    """
    def extract(self, url: str, html_content: str = None) -> dict:
        parsed_url = urlparse(url)
        domain = parsed_url.netloc.replace("www.", "")
        
        result = {
            "success": False,
            "name": None,
            "image": None,
            "source": domain,
            "size_chart": {
                "is_available": False,
                "message": "Size chart unavailable",
                "original_unit": "unknown",
                "normalized_unit": "unknown",
                "sizes": []
            }
        }
        
        if not html_content:
            try:
                html_content = self.fetch_html(url)
            except Exception as e:
                print(f"UnsplashExtractor fetch error: {e}")
                return result

        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Unsplash page title is usually: "Photo by Creator Name on Unsplash"
            # Let's extract that or standard title
            title_tag = soup.find('title')
            title = title_tag.text if title_tag else "Unsplash Fashion Photo"
            
            # Find the main download image URL from meta tags or source sets
            og_image = soup.find('meta', property='og:image')
            image_url = og_image.get('content') if og_image else None
            
            if not image_url:
                # Fallback to link tags
                link_image = soup.find('link', rel='image_src')
                image_url = link_image.get('href') if link_image else None
                
            if title and image_url:
                result["name"] = title.replace(" | Unsplash", "").strip()
                result["image"] = image_url
                result["success"] = True
        except Exception as e:
            print(f"UnsplashExtractor parse error: {e}")
            
        return result

class MockStoreExtractor(BaseExtractor):
    """
    Extractor for our local Mock E-commerce pages.
    Ensures targeted extraction rules work as expected.
    """
    def extract(self, url: str, html_content: str = None) -> dict:
        parsed_url = urlparse(url)
        domain = parsed_url.netloc.replace("www.", "")
        
        result = {
            "success": False,
            "name": None,
            "image": None,
            "source": f"Mock E-Commerce Store ({domain})",
            "size_chart": {
                "is_available": False,
                "message": "Size chart unavailable",
                "original_unit": "unknown",
                "normalized_unit": "unknown",
                "sizes": []
            }
        }
        
        if not html_content:
            try:
                html_content = self.fetch_html(url)
            except Exception as e:
                print(f"MockStoreExtractor fetch error: {e}")
                return result

        # Attempt Size Chart Extraction from HTML content
        size_chart_data = size_chart_extractor.extract_size_chart(html_content)
        result["size_chart"] = size_chart_data

        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Use specific mock selectors if any (e.g. #mock-product-title)
            title_tag = soup.find(id="mock-product-title") or soup.find(class_="mock-product-title")
            image_tag = soup.find(id="mock-product-image") or soup.find(class_="mock-product-image")
            
            title = title_tag.text if title_tag else None
            image = image_tag.get('src') or image_tag.get('href') if image_tag else None
            
            if title and image:
                result["name"] = title.strip()
                result["image"] = image.strip()
                result["success"] = True
        except Exception as e:
            print(f"MockStoreExtractor parse error: {e}")
            
        return result
