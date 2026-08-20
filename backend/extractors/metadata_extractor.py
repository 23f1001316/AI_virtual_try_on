import json
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from extractors.base_extractor import BaseExtractor
from extractors.size_chart_extractor import size_chart_extractor

class MetadataExtractor(BaseExtractor):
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
                print(f"MetadataExtractor HTTP Fetch Error: {e}")
                return result

        # Attempt Size Chart Extraction from HTML content
        size_chart_data = size_chart_extractor.extract_size_chart(html_content)
        result["size_chart"] = size_chart_data

        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # --- 1. Attempt JSON-LD Extraction ---
            json_ld_scripts = soup.find_all('script', type='application/ld+json')
            for script in json_ld_scripts:
                try:
                    data = json.loads(script.string or '')
                    # Schema.org JSON-LD can be a single dict, or a list, or have a '@graph' list
                    products = self._find_products_in_json_ld(data)
                    for prod in products:
                        name = prod.get('name')
                        image = self._parse_json_ld_image(prod.get('image'))
                        if name and image:
                            result["name"] = str(name).strip()
                            result["image"] = self._resolve_url(url, image)
                            result["success"] = True
                            return result
                except (json.JSONDecodeError, TypeError, Exception) as je:
                    print(f"Error parsing JSON-LD script block: {je}")
                    continue

            # --- 2. Attempt Open Graph (OG) Tags ---
            og_title = soup.find('meta', property='og:title') or soup.find('meta', attrs={"name": "og:title"})
            og_image = soup.find('meta', property='og:image') or soup.find('meta', attrs={"name": "og:image"})
            
            title = og_title.get('content') if og_title else None
            image = og_image.get('content') if og_image else None
            
            if title and image:
                result["name"] = str(title).strip()
                result["image"] = self._resolve_url(url, str(image).strip())
                result["success"] = True
                return result

            # --- 3. Attempt Twitter Card Tags ---
            twitter_title = soup.find('meta', attrs={"name": "twitter:title"}) or soup.find('meta', property="twitter:title")
            twitter_image = soup.find('meta', attrs={"name": "twitter:image"}) or soup.find('meta', property="twitter:image")
            
            title = twitter_title.get('content') if twitter_title else title
            image = twitter_image.get('content') if twitter_image else image
            
            if title and image:
                result["name"] = str(title).strip()
                result["image"] = self._resolve_url(url, str(image).strip())
                result["success"] = True
                return result

            # --- 4. Fallback Standard HTML Tags ---
            page_title = soup.find('title')
            # Look for common main image tags or fallback to first large img tag
            img_tag = soup.find('img', id='main-image') or soup.find('img', class_='product-image') or soup.find('img')
            
            title = page_title.text if page_title else None
            image = img_tag.get('src') if img_tag else None
            
            if title and image:
                result["name"] = title.strip()
                result["image"] = self._resolve_url(url, image.strip())
                result["success"] = True
                return result

        except Exception as e:
            print(f"Error executing HTML metadata extraction parsing: {e}")
            
        return result

    def _find_products_in_json_ld(self, data) -> list:
        """Recursively parses JSON-LD graphs/arrays to locate '@type': 'Product' blocks."""
        products = []
        if isinstance(data, list):
            for item in data:
                products.extend(self._find_products_in_json_ld(item))
        elif isinstance(data, dict):
            # Check context type
            if data.get('@type') == 'Product' or data.get('type') == 'Product':
                products.append(data)
            # Check graph
            if '@graph' in data:
                products.extend(self._find_products_in_json_ld(data['@graph']))
            # Check values just in case nested
            for key, val in data.items():
                if isinstance(val, (dict, list)) and key != '@graph':
                    products.extend(self._find_products_in_json_ld(val))
        return products

    def _parse_json_ld_image(self, img_field) -> str:
        """Handles images configured as string, list, or nested objects in Schema.org."""
        if not img_field:
            return ""
        if isinstance(img_field, str):
            return img_field
        if isinstance(img_field, list) and len(img_field) > 0:
            return self._parse_json_ld_image(img_field[0])
        if isinstance(img_field, dict):
            return img_field.get('url', '') or img_field.get('contentUrl', '')
        return ""

    def _resolve_url(self, base_url: str, relative_url: str) -> str:
        """Converts relative URLs (like '/img.jpg') to absolute based on main page URL."""
        if relative_url.startswith(('http://', 'https://')):
            return relative_url
        from urllib.parse import urljoin
        return urljoin(base_url, relative_url)
