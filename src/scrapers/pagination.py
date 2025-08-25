"""Pagination handling for scraping multiple pages of results."""

from typing import Dict, List

from ..models.listing import Listing
from .page_scraper import scrape_listings_from_page


def scrape_all_pages(page, max_pages: int = 100, fetch_details: bool = False, restart_browser_callback=None) -> List[Listing]:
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
    fetch_details : bool
        Whether to fetch detailed information for each listing.
    restart_browser_callback : callable, optional
        Function to call to restart the browser session if needed.

    Returns
    -------
    list of Listing
        All listings aggregated across pages.
    """
    all_listings: List[Listing] = []
    current_page = 1
    
    while True:
        all_listings.extend(scrape_listings_from_page(page, fetch_details, max_retries=2, restart_browser_callback=restart_browser_callback))
        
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
                page.wait_for_timeout(1000)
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
                page.wait_for_timeout(1000)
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