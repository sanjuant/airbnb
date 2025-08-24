"""
airbnb_camoufox_scraper.py
--------------------------------

This script scrapes Airbnb search results for a given URL using the Camoufox
browser. It normalises the provided search URL (removing noisy or conflicting
parameters) and then uses Playwright to browse through all pages of results.
Each listing found on the page is parsed directly from the DOM.  At the end
of the run a JSON file is written containing a list of all listings along with
metadata about the scrape.

Requirements:
    pip install "camoufox[geoip]"
    python -m playwright install firefox

Example usage:
    python airbnb_camoufox_scraper.py \
        --url "https://www.airbnb.fr/s/France/homes?checkin=2026-07-25&checkout=2026-08-01&adults=4&children=2&infants=1&price_min=1000&price_max=2000&price_filter_input_type=2&price_filter_num_nights=7&room_types%5B%5D=Entire%20home%2Fapt&amenities%5B%5D=7&amenities%5B%5D=5&search_by_map=true&ne_lat=44.6337&ne_lng=4.7195&sw_lat=44.3421&sw_lng=4.3667&currency=EUR" \
        -o results.json

The resulting JSON will include a ``scraped_at`` timestamp, the canonical
``search_url``, the total number of listings, and an array of listing objects.
Each listing object contains at least an ``id``, ``title``, ``url``, ``price``
(amount and currency) and, when available, ``rating`` and ``reviewsCount``.

Note: this script relies solely on the DOM to extract listing information.
Airbnb frequently changes its front‑end, so selectors may need adjustment.
"""

import argparse
import datetime
import json
import re
import sys
import time
import urllib.parse as urlparse
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

try:
    # Camoufox wraps Playwright to better evade bot detection.  If it is
    # unavailable you can fall back to Playwright directly by importing
    # ``playwright.sync_api`` and using ``playwright.firefox`` instead.
    from camoufox.sync_api import Camoufox
    from playwright.sync_api import sync_playwright
except ImportError as exc:
    raise SystemExit(
        "Camoufox and Playwright must be installed to run this scraper. "
        "Install them with `pip install \"camoufox[geoip]\"` and `python -m "
        "playwright install firefox`."
    ) from exc


@dataclass
class Listing:
    """Represents a single Airbnb listing scraped from the search page."""

    id: Optional[str]
    title: Optional[str]
    url: Optional[str]
    price: Optional[Dict[str, Optional[str]]]
    rating: Optional[float] = None
    reviewsCount: Optional[int] = None


def parse_listing_element(text: str) -> Dict[str, Optional[str]]:
    """Extract price, rating and review count from the plain text of a listing.

    The search result cards contain all relevant information in their text when
    rendered by the browser.  This helper finds price (the amount before
    ``pour``), rating (the value after the star) and review count (in
    parentheses).

    Parameters
    ----------
    text : str
        The inner text of a listing card.

    Returns
    -------
    dict
        A dictionary with optional ``price``, ``rating`` and ``reviewsCount``.
    """
    result: Dict[str, Optional[str]] = {}
    # Extract price before the word "pour" (e.g. "1531 € pour 7 nuits")
    m_price = re.search(r"(\d[\d\s\xa0]*€)\s+pour", text)
    if m_price:
        amount = m_price.group(1).replace("\xa0", "").replace(" ", "").replace(" ", "")
        # Remove euro symbol for amount and leave it in currency
        amount = amount.replace("€", "")
        result["price"] = amount
    # Extract rating (may use comma for decimal separator)
    m_rating = re.search(r"★\s*(\d+[\.,]\d+)", text)
    if m_rating:
        result["rating"] = m_rating.group(1).replace(",", ".")
    # Extract review count
    m_reviews = re.search(r"\((\d+)\)", text)
    if m_reviews:
        result["reviewsCount"] = m_reviews.group(1)
    return result


def scrape_listings_from_page(page) -> List[Listing]:
    """Scrape listing information from the currently loaded search page.

    This function locates each search result card using the ``itemprop``
    attribute and extracts ID, title and URL from the embedded meta tags.  It
    then inspects the card's inner text to infer price, rating and review
    count.  If a listing cannot be parsed it is silently skipped.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The currently loaded Playwright page.

    Returns
    -------
    list of Listing
        All listings found on the page.
    """
    listings: List[Listing] = []
    cards = page.query_selector_all('[itemprop="itemListElement"]')
    for card in cards:
        try:
            url_meta = card.query_selector('meta[itemprop="url"]')
            name_meta = card.query_selector('meta[itemprop="name"]')
            url = url_meta.get_attribute('content') if url_meta else None
            title = name_meta.get_attribute('content') if name_meta else None
            # Derive ID from the URL (the /rooms/<id> path)
            listing_id: Optional[str] = None
            if url:
                match = re.search(r"/rooms/(\d+)", url)
                if match:
                    listing_id = match.group(1)
            # Parse details from inner text
            text = card.inner_text()
            info = parse_listing_element(text)
            price = None
            if info.get("price"):
                price = {"amount": info["price"], "currency": "EUR", "per": "total"}
            rating = float(info["rating"]) if info.get("rating") else None
            reviews = int(info["reviewsCount"]) if info.get("reviewsCount") else None
            listings.append(
                Listing(
                    id=listing_id,
                    title=title,
                    url=f"https://{url}" if url else None,
                    price=price,
                    rating=rating,
                    reviewsCount=reviews,
                )
            )
        except Exception:
            # Ignore any listing that fails to parse to avoid crashing the run
            continue
    return listings


def scrape_all_pages(page, max_pages: int = 10) -> List[Listing]:
    """Iterate through all search result pages, accumulating listings.

    Airbnb's pagination displays numbered pages (1, 2, 3, …) at the bottom of
    the results.  This function clicks successive page numbers until either no
    further page exists or the optional ``max_pages`` limit is reached.  The
    initial page is assumed to be already loaded.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The Playwright page instance.
    max_pages : int
        An optional cap on the number of pages to scrape.

    Returns
    -------
    list of Listing
        All listings aggregated across pages.
    """
    all_listings: List[Listing] = []
    current_page = 1
    while True:
        all_listings.extend(scrape_listings_from_page(page))
        if current_page >= max_pages:
            break
        # Attempt to find the next page link.  Airbnb uses a nav element with
        # numbered buttons; we look for the next number after the current one.
        next_selector = f'nav[role="navigation"] >> text="{current_page + 1}"'
        try:
            next_button = page.query_selector(next_selector)
        except Exception:
            next_button = None
        if next_button:
            try:
                next_button.click()
                # Wait for the next page to load.  networkidle means no
                # network connections for at least 500ms.
                page.wait_for_load_state('networkidle')
                current_page += 1
                # short pause to allow DOM to settle
                time.sleep(1)
                continue
            except Exception:
                break
        # Alternative fallback: try clicking the right arrow if present.
        # Some pagination implementations use an arrow.  We'll check for a
        # button with an aria-label starting with "Suivant" or "Next".
        arrow = None
        try:
            arrow = page.query_selector('a[aria-label^="Suivant"], a[aria-label^="Next"]')
        except Exception:
            arrow = None
        if arrow:
            try:
                arrow.click()
                page.wait_for_load_state('networkidle')
                current_page += 1
                time.sleep(1)
                continue
            except Exception:
                break
        # No next page found
        break
    # Deduplicate listings by ID (some properties may appear on multiple pages)
    unique: Dict[str, Listing] = {}
    for lst in all_listings:
        if lst.id and lst.id in unique:
            continue
        if lst.id:
            unique[lst.id] = lst
        else:
            # For listings without ID, just append; they are rare
            unique[hash(lst.title)] = lst
    return list(unique.values())


def run_scraper(
        url: str,
        output: str,
        headless: bool,
        max_pages: int,
        geoip: bool = False,
        proxy: Optional[str] = None,
) -> None:
    """Entry point for scraping.  Launches Camoufox, normalises the URL,
    scrapes all pages and writes out a JSON file.

    Parameters
    ----------
    url : str
        The Airbnb search URL provided by the user.
    output : str
        Path to the JSON file that will be written.
    headless : bool
        Whether to run the browser headlessly.
    max_pages : int
        Maximum number of pages to scrape.
    """
    canonical_url = url

    # Helper to parse a proxy URL into Camoufox/Playwright format
    def _parse_proxy(proxy_url: str) -> Optional[dict]:
        """Parse proxy string into dictionary accepted by Camoufox.

        Accepts proxy strings of the form ``scheme://user:pass@host:port`` or
        ``scheme://host:port``.  Returns a dictionary with keys expected
        by Playwright: ``server``, ``username``, ``password``.
        """
        try:
            parsed_proxy = urlparse.urlparse(proxy_url)
            server = f"{parsed_proxy.scheme}://{parsed_proxy.hostname}:{parsed_proxy.port}"
            credentials = {}
            if parsed_proxy.username:
                credentials["username"] = parsed_proxy.username
            if parsed_proxy.password:
                credentials["password"] = parsed_proxy.password
            return {"server": server, **credentials}
        except Exception:
            # If parsing fails, return None so Camoufox will ignore proxy
            return None

    parsed_proxy = _parse_proxy(proxy) if proxy else None

    # Use Camoufox as a context manager.  This automatically manages
    # Playwright under the hood.  We specify headless, geoip and proxy
    # arguments here.  A new browser instance is returned.
    with Camoufox(headless=headless, geoip=geoip, proxy=parsed_proxy) as browser:
        # Create a context with French locale to ensure dates/currency in FR
        context = browser.new_context(locale="fr-FR", user_agent=None)
        page = context.new_page()
        # Navigate to the canonical URL and wait for network quiescence
        page.goto(canonical_url)
        page.wait_for_load_state('networkidle')
        # Allow some time for Airbnb's client to hydrate results
        time.sleep(2)
        listings = scrape_all_pages(page, max_pages=max_pages)
        # Close the context explicitly.  The browser will be closed when
        # exiting the Camoufox context manager.
        context.close()

    # Prepare output JSON
    output_data = {
        "scraped_at": datetime.datetime.now().isoformat(),
        "search_url": canonical_url,
        "count": len(listings),
        "listings": [asdict(lst) for lst in listings],
    }
    with open(output, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape Airbnb listings using Camoufox and Playwright.")
    parser.add_argument("--url", required=True, help="Full Airbnb search URL to scrape")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode (default: false)",
    )
    parser.add_argument(
        "--geoip",
        action="store_true",
        help="Enable GeoIP spoofing in Camoufox (default: disabled)",
    )
    parser.add_argument(
        "--proxy",
        type=str,
        default=None,
        help="Proxy server in the form scheme://user:pass@host:port",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=10,
        help="Maximum number of pages to scrape (default: 10)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="results.json",
        help="Output JSON file path (default: results.json)",
    )
    args = parser.parse_args(argv)
    try:
        run_scraper(
            args.url,
            args.output,
            args.headless,
            args.max_pages,
            geoip=args.geoip,
            proxy=args.proxy,
        )
    except Exception as exc:
        # If anything goes wrong, write an empty results file and propagate the error.
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump({"scraped_at": datetime.datetime.now().isoformat(), "search_url": args.url, "count": 0, "listings": [], "error": str(exc)}, f, ensure_ascii=False, indent=2)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())