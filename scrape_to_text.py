import os
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse

# List the exact pages you want to scrape locally
TARGET_URLS = [

    "https://www.pallmalldental.co.uk/",
    "https://www.pallmalldental.co.uk/about-us/",
    "https://www.pallmalldental.co.uk/dental-team/",
    "https://www.pallmalldental.co.uk/dental-fees/",
    "https://www.pallmalldental.co.uk/contact-us/",
    "https://www.pallmalldental.co.uk/invisalign-london/",
    "https://www.pallmalldental.co.uk/dental-implants-london/",
    "https://www.pallmalldental.co.uk/teeth-whitening-london/",
    "https://www.pallmalldental.co.uk/porcelain-veneers-london/",
    "https://www.pallmalldental.co.uk/facial-aesthetics-treatment-guide/"
]


DOCS_DIR = "docs"

def scrape_and_save():
    if not os.path.exists(DOCS_DIR):
        os.makedirs(DOCS_DIR)

    for url in TARGET_URLS:
        print(f"🕷️ Scraping {url}...")
        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code != 200:
                print(f"   ⚠️ Skipped (Status {response.status_code})")
                continue

            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove junk
            for element in soup(["script", "style", "nav", "footer", "header", "form", "noscript", "iframe"]):
                element.decompose()
                
            text = soup.get_text(separator='\n')
            
            # Clean up extra blank lines
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            clean_text = '\n'.join(chunk for chunk in chunks if chunk)
            
            # Create a safe filename from the URL
            parsed_url = urlparse(url)
            filename = parsed_url.path.strip("/").replace("/", "_")
            if not filename:
                filename = "homepage"
            
            filepath = os.path.join(DOCS_DIR, f"{filename}.txt")
            
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(clean_text)
                
            print(f"   ✅ Saved to docs/{filename}.txt")
            
        except Exception as e:
            print(f"   ❌ Failed: {e}")

if __name__ == "__main__":
    scrape_and_save()
    print("\n🎉 Done! Now run 'python ingest.py' to build the database.")