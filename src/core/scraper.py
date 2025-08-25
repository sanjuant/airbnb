"""Core scraper functionality and orchestration."""

import re
from typing import Optional

try:
    from camoufox.sync_api import Camoufox
except ImportError as exc:
    raise SystemExit(
        "Camoufox and Playwright must be installed to run this scraper. "
        "Install them with `pip install \"camoufox[geoip]\"` and `python -m "
        "playwright install firefox`."
    ) from exc

from ..models.listing import Location
from ..parsers.location_parser import parse_location_string, enrich_location_with_french_api
from ..scrapers.pagination import scrape_all_pages
from ..scrapers.detail_scraper import scrape_listing_details
from ..utils.proxy import parse_proxy
from ..utils.data_manager import DataManager


def run_scraper(
        url: str,
        output: str,
        headless: bool,
        max_pages: int,
        geoip: bool = False,
        proxy: Optional[str] = None,
        fetch_details: bool = False,
        data_manager: Optional[DataManager] = None,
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
    geoip : bool
        Whether to enable GeoIP spoofing.
    proxy : str, optional
        Proxy server URL.
    fetch_details : bool
        Whether to fetch detailed information for each listing.
    data_manager : DataManager, optional
        Custom data manager instance. If None, creates a default DataManager.
    """
    canonical_url = url
    parsed_proxy = parse_proxy(proxy) if proxy else None
    
    # Initialize data manager if not provided
    if data_manager is None:
        data_manager = DataManager(output)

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
        page.wait_for_timeout(2000)
        
        # Extract and display total number of listings from page header
        try:
            header_element = page.query_selector('[data-testid="stays-page-heading"]')
            if header_element:
                header_text = header_element.inner_text()
                # Extract number from text like "19 logements dans la zone de la carte"
                match = re.search(r'(\d+)\s*logements?', header_text)
                if match:
                    total_count = match.group(1)
                    print(f"Found {total_count} total listings in search area, starting scraping...")
                else:
                    print("Starting scraping...")
            else:
                print("Starting scraping...")
        except:
            print("Starting scraping...")
        
        # First, collect all basic listings without details
        listings = scrape_all_pages(page, max_pages=max_pages, fetch_details=False)
        
        # Save initial results (without details)
        data_manager.save_initial_results(canonical_url, listings)
        
        # Then, if details are requested, fetch them for each listing
        if fetch_details:
            print(f"Fetching detailed information for {len(listings)} listings...")
            for i, listing in enumerate(listings):
                if listing.url:
                    print(f"Processing listing {i+1}/{len(listings)}: {listing.title}")
                    try:
                        details = scrape_listing_details(page, listing.url)
                        # Update the listing with detailed information
                        listing.guests = int(details['guests']) if details.get('guests') else None
                        listing.bedrooms = int(details['bedrooms']) if details.get('bedrooms') else None  
                        listing.beds = int(details['beds']) if details.get('beds') else None
                        listing.bathrooms = float(details['bathrooms']) if details.get('bathrooms') else None
                        # Update price from detail page if available
                        if details.get('price'):
                            listing.price = {"amount": details['price'], "currency": "EUR", "per": "total"}
                        # Create Location object from scraped data
                        if details.get('location') or (details.get('latitude') and details.get('longitude')):
                            # Get GPS coordinates if available
                            lat = details.get('latitude')
                            lng = details.get('longitude')
                            
                            # Create structured location object with API enrichment
                            if details.get('location'):
                                listing.location = parse_location_string(details['location'], enrich_with_api=True)
                            else:
                                listing.location = Location()
                            
                            # Set GPS coordinates
                            if lat and lng:
                                listing.location.latitude = float(lat)
                                listing.location.longitude = float(lng)
                            
                            # If we have GPS but no detailed location info, try reverse geocoding
                            if lat and lng and (not listing.location.city or not listing.location.department):
                                enriched_data = enrich_location_with_french_api(lat=lat, lng=lng)
                                if not listing.location.city and enriched_data.get('city'):
                                    listing.location.city = enriched_data['city']
                                if not listing.location.department and enriched_data.get('department'):
                                    listing.location.department = enriched_data['department']
                                if not listing.location.region and enriched_data.get('region'):
                                    listing.location.region = enriched_data['region']
                                if not listing.location.country:
                                    listing.location.country = "France"
                        else:
                            listing.location = None
                        # Update images with those from detail page if available
                        if details.get('images'):
                            listing.images = details['images']
                        # Update amenities from detail page if available
                        if details.get('amenities'):
                            listing.amenities = details['amenities']
                        
                        # Save progress after each listing
                        data_manager.update_and_save_progress(listings)
                        print(f"  -> Updated and saved (guests: {listing.guests}, bedrooms: {listing.bedrooms}, beds: {listing.beds}, bathrooms: {listing.bathrooms})")
                        
                    except Exception as e:
                        print(f"Error processing listing {listing.title}: {e}")
                        continue
        # Close the context explicitly.  The browser will be closed when
        # exiting the Camoufox context manager.
        context.close()