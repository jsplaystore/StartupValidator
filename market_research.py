"""
Real market-size retrieval.

Instead of trusting the LLM's market-size guess, we search the web for actual
published figures, extract dollar amounts and CAGR from titles + result
snippets, and return verified numbers (with their source) to feed into scoring.

Uses Mojeek, an independent search engine that serves plain server-rendered
HTML. Google/Bing/DuckDuckGo all return bot-challenge pages to a plain
requests.get, so they are not usable here.

If nothing usable is found this returns None, and the caller falls back to the
LLM's estimate.
"""

import re
import time
import statistics
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote_plus, urlparse

_session = requests.Session()
_last_request = [0.0]      # module-level throttle timestamp
MIN_INTERVAL = 2.0         # seconds between searches; Mojeek 403s if hammered

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0 Safari/537.36',
    'Accept-Language': 'en-US,en;q=0.9',
}

MULTIPLIERS = {
    'trillion': 1e12, 'tn': 1e12,
    'billion': 1e9, 'bn': 1e9,
    'million': 1e6, 'mn': 1e6,
}

# Requires an explicit currency marker so we don't match "12 million users".
# Handles commas: "USD 2,268 Million", "$12.5 billion", "US$ 4 Bn"
MONEY_RE = re.compile(
    r'(?:us\$|usd|\$)\s?([\d,]+(?:\.\d+)?)\s*(trillion|billion|million|bn|mn|tn)\b',
    re.IGNORECASE
)

# "CAGR of 12.5%", "CAGR 12.5%", "12.5% CAGR", "growing at a CAGR of 12.5%"
CAGR_RE = re.compile(
    r'cagr\s*(?:of\s*)?(\d+(?:\.\d+)?)\s?%'
    r'|(\d+(?:\.\d+)?)\s?%\s*cagr',
    re.IGNORECASE
)

SEARCH_URL = "https://www.mojeek.com/search?q={}"


def _extract_money(text):
    """Return list of dollar amounts found in text."""
    out = []
    for amount, unit in MONEY_RE.findall(text):
        mult = MULTIPLIERS.get(unit.lower())
        if not mult:
            continue
        try:
            value = float(amount.replace(',', '')) * mult
        except ValueError:
            continue
        # Sanity bounds: ignore absurd figures ($1k TAM, $500T TAM)
        if 1e5 <= value <= 1e14:
            out.append(value)
    return out


def _extract_cagr(text):
    """Return list of CAGR percentages found in text."""
    out = []
    for a, b in CAGR_RE.findall(text):
        val = a or b
        if not val:
            continue
        try:
            pct = float(val)
        except ValueError:
            continue
        if 0 < pct < 100:  # sanity bound
            out.append(pct)
    return out


def _throttle():
    """Space out requests; Mojeek returns 403 if hit too fast."""
    elapsed = time.time() - _last_request[0]
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request[0] = time.time()


def _fetch(query, timeout, retries=2):
    """Fetch a search page, throttled, retrying with backoff on 403/429."""
    for attempt in range(retries + 1):
        _throttle()
        try:
            resp = _session.get(SEARCH_URL.format(quote_plus(query)),
                                headers=HEADERS, timeout=timeout)
            if resp.status_code in (403, 429):
                wait = 2 ** attempt
                print(f"[market_research] {resp.status_code} on '{query}', "
                      f"backing off {wait}s")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as e:
            print(f"[market_research] fetch failed: {e}")
            if attempt == retries:
                return None
            time.sleep(2 ** attempt)
    return None


def _query_variants(keywords):
    """Progressively broader queries: niche phrasings often return no figures."""
    words = keywords.split()
    variants = [f"{keywords} market size CAGR"]
    if len(words) > 2:
        # Drop leading qualifiers: "freelance design marketplace" -> "design marketplace"
        variants.append(f"{' '.join(words[-2:])} market size CAGR")
    variants.append(f"{words[-1]} market size")
    return variants


def _scrape_figures(html):
    """Pull money + CAGR figures out of a Mojeek results page."""
    soup = BeautifulSoup(html, 'html.parser')
    results = soup.select('ul.results-standard li')

    money_all = []
    cagr_all = []
    best_source = None   # first result that yielded a dollar figure
    sources_hit = 0

    for item in results[:10]:
        link = item.select_one('a.title')
        snippet_el = item.select_one('p.s')
        if not link:
            continue

        title = link.get_text(' ', strip=True)
        snippet = snippet_el.get_text(' ', strip=True) if snippet_el else ''
        # CAGR is very often in the title ("Recipe Apps Market | CAGR of 13.5%")
        text = f"{title} {snippet}"

        monies = _extract_money(text)
        cagrs = _extract_cagr(text)

        if monies or cagrs:
            sources_hit += 1
        money_all.extend(monies)
        cagr_all.extend(cagrs)

        if monies and best_source is None:
            href = link.get('href', '')
            domain = urlparse(href).netloc.replace('www.', '')
            best_source = (href, domain, snippet[:220] or title[:220])

    return money_all, cagr_all, best_source, sources_hit


def research_market(keywords, timeout=10):
    """Search for real market-size data.

    Tries progressively broader queries until dollar figures are found.
    Returns a dict with verified figures, or None if nothing usable was found:
        {
            "tam_usd": float,           # median of figures found
            "growth_pct": float|None,   # median CAGR found
            "source_url": str,
            "source_domain": str,
            "snippet": str,
            "query": str,               # the query that actually worked
            "n_figures": int,
            "n_sources": int,
        }
    """
    if not keywords or not keywords.strip():
        return None

    for query in _query_variants(keywords.strip()):
        html = _fetch(query, timeout)
        if not html:
            continue

        money_all, cagr_all, best_source, sources_hit = _scrape_figures(html)
        if not money_all:
            print(f"[market_research] no figures for '{query}', broadening")
            continue

        src_url, src_domain, snippet = best_source or ('', '', '')
        return {
            "tam_usd": statistics.median(money_all),
            "growth_pct": statistics.median(cagr_all) if cagr_all else None,
            "source_url": src_url,
            "source_domain": src_domain,
            "snippet": snippet,
            "query": query,
            "n_figures": len(money_all),
            "n_sources": sources_hit,
        }

    return None
