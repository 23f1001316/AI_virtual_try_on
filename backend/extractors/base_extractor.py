import requests

class BaseExtractor:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5"
        }
        self.timeout = 10  # Seconds

    def fetch_html(self, url: str) -> str:
        try:
            response = requests.get(url, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            print(f"Error fetching {url}: {e}")
            raise Exception(f"Failed to load the webpage: {str(e)}")

    def extract(self, url: str, html_content: str = None) -> dict:
        """
        Extract product information. Must return a dict:
        {
            "success": bool,
            "name": str or None,
            "image": str or None,
            "source": str
        }
        """
        raise NotImplementedError("Subclasses must implement extract()")
