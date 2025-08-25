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
from ..utils.sqlite_data_manager import SQLiteDataManager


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
        context = browser.new_context(locale="fr-FR")
        page = context.new_page()
        
        def restart_browser_session(url: str):
            """Restart browser session by creating new context and page."""
            nonlocal context, page
            try:
                # Close current context
                context.close()
                # Create new context and page
                context = browser.new_context(locale="fr-FR")
                page = context.new_page()
                # Navigate to the URL
                page.goto(url, wait_until='networkidle')
                page.wait_for_timeout(2000)
                return page
            except Exception as e:
                print(f"Failed to restart browser session: {e}")
                return None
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
        listings = scrape_all_pages(page, max_pages=max_pages, fetch_details=False, restart_browser_callback=restart_browser_session)
        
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


def update_existing_listings_details(
    filter_type: str,
    filter_value: str,
    headless: bool,
    geoip: bool = False,
    proxy: Optional[str] = None,
    data_manager: Optional[SQLiteDataManager] = None,
) -> None:
    """Update details of existing listings in database without scraping search pages.

    Parameters
    ----------
    filter_type : str
        Type of filter to apply ('all', 'missing-location', 'missing-details', 
        'city', 'department', 'region', 'country', 'ids')
    filter_value : str
        Value for the filter (required for city, department, region, country, ids)
    headless : bool
        Whether to run the browser headlessly.
    geoip : bool
        Whether to enable GeoIP spoofing.
    proxy : str, optional
        Proxy server URL.
    data_manager : SQLiteDataManager, optional
        SQLite data manager instance. Must be provided.
    """
    if not isinstance(data_manager, SQLiteDataManager):
        raise ValueError("update_existing_listings_details requires SQLiteDataManager")
    
    parsed_proxy = parse_proxy(proxy) if proxy else None
    
    # Get listings to update from database
    listings_to_update = data_manager.get_listings_for_update(filter_type, filter_value)
    
    if not listings_to_update:
        print("No listings found matching the specified criteria.")
        return
    
    print(f"Found {len(listings_to_update)} listings to update.")
    
    # Use Camoufox to scrape details for each listing
    with Camoufox(headless=headless, geoip=geoip, proxy=parsed_proxy) as browser:
        # Create a context with French locale to ensure dates/currency in FR
        context = browser.new_context(locale="fr-FR", user_agent=None)
        page = context.new_page()
        
        # Process each listing
        for i, db_listing in enumerate(listings_to_update):
            if not db_listing.url:
                print(f"Skipping listing {db_listing.id}: No URL available")
                continue
                
            print(f"Processing listing {i+1}/{len(listings_to_update)}: {db_listing.title} (ID: {db_listing.id})")
            
            try:
                # Scrape details from the listing's detail page
                details = scrape_listing_details(page, db_listing.url)
                
                # Convert database listing to Listing object for updating
                listing = _convert_db_listing_to_listing(db_listing, details)
                
                # Update the listing with detailed information
                listing.guests = int(details['guests']) if details.get('guests') else listing.guests
                listing.bedrooms = int(details['bedrooms']) if details.get('bedrooms') else listing.bedrooms
                listing.beds = int(details['beds']) if details.get('beds') else listing.beds
                listing.bathrooms = float(details['bathrooms']) if details.get('bathrooms') else listing.bathrooms
                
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
                
                # Update images with those from detail page if available
                if details.get('images'):
                    listing.images = details['images']
                
                # Update amenities from detail page if available
                if details.get('amenities'):
                    listing.amenities = details['amenities']
                
                # Save the updated listing to database
                data_manager.update_single_listing(listing)
                
                print(f"  -> Updated: guests={listing.guests}, bedrooms={listing.bedrooms}, beds={listing.beds}, bathrooms={listing.bathrooms}, location={listing.location.city}, price={listing.price['amount']}")
                
            except Exception as e:
                print(f"  -> Error updating listing {db_listing.id}: {e}")
                continue
        
        context.close()
    
    print(f"Completed updating {len(listings_to_update)} listings.")


def _convert_db_listing_to_listing(db_listing, details: dict = None):
    """Convert a database listing to a Listing object for updating."""
    from ..models.listing import Listing
    
    # Create price dict if we have price information
    price = None
    if db_listing.price_amount:
        price = {
            "amount": str(db_listing.price_amount),
            "currency": db_listing.price_currency or "EUR", 
            "per": db_listing.price_per or "total"
        }
    
    # Create the listing object
    listing = Listing(
        id=db_listing.id,
        title=db_listing.title,
        url=db_listing.url,
        price=price,
        rating=db_listing.rating,
        reviewsCount=db_listing.reviews_count,
        guests=db_listing.guests,
        bedrooms=db_listing.bedrooms,
        beds=db_listing.beds,
        bathrooms=db_listing.bathrooms,
        guestFavorite=db_listing.guest_favorite,
        superhost=db_listing.superhost,
        location=None,  # Will be set if needed
        images=[],      # Will be set if needed
        amenities=[]    # Will be set if needed
    )
    
    return listing