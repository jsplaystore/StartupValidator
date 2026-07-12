import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import quote_plus, urlparse
import time

def clean_text(text):
    """Clean and normalize text"""
    if not text:
        return ""
    return ' '.join(text.split())

def search_company(company_name):
    """Search for company website and info"""
    try:
        # Simple Google search to find company website
        search_query = quote_plus(f"{company_name} official website")
        url = f"https://www.google.com/search?q={search_query}"

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        response = requests.get(url, headers=headers, timeout=5)
        soup = BeautifulSoup(response.text, 'html.parser')

        # Try to extract the first result link
        links = soup.find_all('a')
        website = None

        for link in links:
            href = link.get('href', '')
            if '/url?q=' in href:
                website = href.split('/url?q=')[1].split('&')[0]
                if website.startswith('http'):
                    break

        return website
    except Exception as e:
        print(f"Error searching for {company_name}: {e}")
        return None

def scrape_website_info(url):
    """Scrape basic information from a website"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        response = requests.get(url, headers=headers, timeout=5)
        soup = BeautifulSoup(response.text, 'html.parser')

        # Extract meta description
        description = ""
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            description = meta_desc.get('content', '')

        # Extract title
        title = soup.title.string if soup.title else ""

        # Try to find pricing indicators
        pricing_keywords = ['pricing', 'price', 'plans', 'cost', '$']
        has_pricing = False
        pricing_text = ""

        body_text = soup.get_text().lower()
        for keyword in pricing_keywords:
            if keyword in body_text:
                has_pricing = True
                # Try to extract some pricing context
                paragraphs = soup.find_all(['p', 'div', 'span'])
                for p in paragraphs:
                    text = p.get_text()
                    if keyword in text.lower() and len(text) < 200:
                        pricing_text = clean_text(text)
                        break
                break

        return {
            'title': clean_text(title),
            'description': clean_text(description),
            'has_pricing': has_pricing,
            'pricing_hint': pricing_text[:200] if pricing_text else "No pricing info found"
        }

    except Exception as e:
        print(f"Error scraping {url}: {e}")
        return None

def scrape_competitor_info(competitors):
    """Scrape information about competitors"""
    results = []

    for competitor in competitors:
        # Extract company name (remove descriptions in parentheses or after dashes)
        company_name = re.split(r'[\(\-\:]', competitor)[0].strip()

        print(f"Searching for: {company_name}")

        competitor_info = {
            'name': company_name,
            'original': competitor,
            'website': None,
            'info': None
        }

        # Search for the company
        website = search_company(company_name)

        if website:
            competitor_info['website'] = website

            # Scrape the website
            time.sleep(1)  # Be respectful with requests
            info = scrape_website_info(website)
            competitor_info['info'] = info

        results.append(competitor_info)
        time.sleep(2)  # Rate limiting

    return results
