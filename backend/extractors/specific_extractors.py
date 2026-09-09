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
    MOCK_TEMPLATES = {
        "product-sizechart": """<!DOCTYPE html><html><head><title>Mock Size Chart Page</title></head><body><div class="product-container"><h1 id="mock-product-title">Tailored Oxford Shirt</h1><img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" /><div id="size-guide"><h2>Size Guide (in inches)</h2><table class="size-table"><thead><tr><th>Size</th><th>Chest (in)</th><th>Waist (in)</th><th>Shoulder (in)</th></tr></thead><tbody><tr><td>S</td><td>34-36</td><td>28-30</td><td>16.5</td></tr><tr><td>M</td><td>38-40</td><td>32-34</td><td>17.5</td></tr><tr><td>L</td><td>42-44</td><td>36-38</td><td>18.5</td></tr></tbody></table></div></div></body></html>""",
        "product-og": """<!DOCTYPE html><html><head><title>Mock Open Graph Page</title><meta property="og:title" content="Classic Knit Sweater" /><meta property="og:image" content="/static/test_image.jpg" /><meta property="og:description" content="A warm classic knit sweater mock product." /></head><body><h1 id="mock-product-title">Classic Knit Sweater</h1><img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" /></body></html>""",
        "product-jsonld": """<!DOCTYPE html><html><head><title>Mock JSON-LD Page</title><script type="application/ld+json">{"@context": "https://schema.org/", "@type": "Product", "name": "Vintage Denim Jeans", "image": ["/static/test_image.jpg"], "description": "High-quality vintage denim jeans."}</script></head><body><h1 id="mock-product-title">Vintage Denim Jeans</h1><img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" /></body></html>""",
        "product-custom": """<!DOCTYPE html><html><head><title>Mock Custom Selector Page</title></head><body><div class="product-container"><h1 id="mock-product-title">Retro Cotton Hoodie</h1><img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" /><p>Testing fallback custom id/class selector parsing rules.</p></div></body></html>"""
    }

    def _get_mock_fallback(self, url: str) -> str:
        url_lower = url.lower()
        for key, template in self.MOCK_TEMPLATES.items():
            if key in url_lower:
                return template
        return self.MOCK_TEMPLATES["product-sizechart"]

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
                print(f"MockStoreExtractor fetch error: {e}, using internal mock fallback")
                html_content = self._get_mock_fallback(url)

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

            if not title:
                og_title = soup.find('meta', property='og:title')
                title = og_title.get('content') if og_title else None

            if not image:
                og_img = soup.find('meta', property='og:image')
                image = og_img.get('content') if og_img else None
            
            if title and image:
                result["name"] = title.strip()
                result["image"] = image.strip()
                result["success"] = True
            elif title or image:
                result["name"] = (title or "Mock Product").strip()
                result["image"] = (image or "/static/test_image.jpg").strip()
                result["success"] = True
        except Exception as e:
            print(f"MockStoreExtractor parse error: {e}")
            
        return result


class AmazonExtractor(BaseExtractor):
    """
    Specific extractor for Amazon product pages (amazon.com, amazon.in, etc.).
    Extracts high-resolution product image and title while utilizing size_chart_extractor.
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
                print(f"AmazonExtractor fetch error: {e}")
                return result

        # Size chart extraction
        size_chart_data = size_chart_extractor.extract_size_chart(html_content)
        result["size_chart"] = size_chart_data

        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Title extraction
            title_el = soup.find(id="productTitle")
            title = title_el.text.strip() if title_el else None
            
            if not title:
                og_title = soup.find('meta', property='og:title') or soup.find('meta', attrs={"name": "og:title"})
                title = og_title.get('content').strip() if og_title and og_title.get('content') else None
                
            if not title:
                title_tag = soup.find('title')
                title = title_tag.text.strip() if title_tag else "Amazon Product"
                
            # Clean up title
            if title:
                title = title.split(" : ")[0].strip()

            # Image extraction (High-Res Amazon image priority)
            image_url = None
            landing_img = soup.find('img', id='landingImage') or soup.find('img', id='imgBlkFront')
            
            if landing_img:
                image_url = landing_img.get('data-old-hires')
                if not image_url and landing_img.get('data-a-dynamic-image'):
                    try:
                        import json
                        dyn_imgs = json.loads(landing_img.get('data-a-dynamic-image'))
                        if dyn_imgs:
                            # Select image with highest resolution (max width/height)
                            image_url = max(dyn_imgs.keys(), key=lambda k: dyn_imgs[k][0] * dyn_imgs[k][1])
                    except Exception:
                        pass
                if not image_url:
                    image_url = landing_img.get('src')

            if not image_url:
                # Search for any high quality media-amazon image tag
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if 'media-amazon.com/images/I/' in src and not src.endswith('.gif'):
                        image_url = src
                        break

            if title and image_url:
                result["name"] = title
                result["image"] = image_url
                result["success"] = True

        except Exception as e:
            print(f"AmazonExtractor parse error: {e}")
            
        return result

