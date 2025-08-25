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
        --url "https://www.airbnb.fr/s/France/homes?refinement_paths[]=%2Fhomes&checkin=2026-07-25&checkout=2026-08-01&date_picker_type=calendar&adults=4&guests=1&search_type=filter_change&flexible_trip_lengths[]=one_week&monthly_start_date=2025-09-01&monthly_length=3&monthly_end_date=2025-12-01&price_filter_input_type=2&price_filter_num_nights=7&channel=EXPLORE&zoom_level=11&acp_id=9f6ca1c7-be74-42c1-9a76-34375094d13c&source=structured_search_input_header&place_id=ChIJMVd4MymgVA0R99lHx5Y__Ws&query=France&search_mode=regular_search&ne_lat=44.63371450672194&ne_lng=4.719514708871543&sw_lat=44.342057664396116&sw_lng=4.36673258072787&zoom=11.35782429407908&search_by_map=true&children=2&infants=1&amenities[]=7&amenities[]=5&selected_filter_order[]=amenities%3A7&selected_filter_order[]=amenities%3A5&selected_filter_order[]=price_min%3A1000&selected_filter_order[]=price_max%3A2000&selected_filter_order[]=room_types%3AEntire home%2Fapt&selected_filter_order[]=min_bedrooms%3A2&selected_filter_order[]=min_beds%3A3&selected_filter_order[]=min_bathrooms%3A2&update_selected_filters=true&price_min=1000&price_max=2000&room_types[]=Entire home%2Fapt&min_bedrooms=2&min_beds=3&min_bathrooms=2&pagination_search=true" \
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
import urllib.parse as urlparse
import urllib.request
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
class Location:
    """Represents location information for an Airbnb listing."""
    
    city: Optional[str] = None
    department: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    full_address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@dataclass
class Listing:
    """Represents a single Airbnb listing scraped from the search page."""

    id: Optional[str]
    title: Optional[str]
    url: Optional[str]
    price: Optional[Dict[str, Optional[str]]]
    rating: Optional[float] = None
    reviewsCount: Optional[int] = None
    guests: Optional[int] = None
    bedrooms: Optional[int] = None
    beds: Optional[int] = None
    bathrooms: Optional[float] = None
    location: Optional[Location] = None
    images: Optional[List[str]] = None
    guestFavorite: Optional[bool] = None
    superhost: Optional[bool] = None
    amenities: Optional[List[str]] = None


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
    # Extract rating and review count (format: "4,97 (34)" or "★ 4,97 (34)")
    # Try with star first
    m_rating = re.search(r"★\s*(\d+[\.,]\d+)", text)
    if m_rating:
        result["rating"] = m_rating.group(1).replace(",", ".")
    else:
        # Try without star (format: "4,97 (34)")
        m_rating = re.search(r"(\d+[\.,]\d+)\s*\(\d+\)", text)
        if m_rating:
            result["rating"] = m_rating.group(1).replace(",", ".")
    
    # Extract review count
    m_reviews = re.search(r"\((\d+)\)", text)
    if m_reviews:
        result["reviewsCount"] = m_reviews.group(1)
    return result


def enrich_location_with_french_api(city: str = None, lat: float = None, lng: float = None) -> Dict[str, Optional[str]]:
    """Enrich location data using French government API (Base Adresse Nationale).
    
    Parameters
    ----------
    city : str, optional
        City name to search for
    lat : float, optional
        Latitude for reverse geocoding
    lng : float, optional
        Longitude for reverse geocoding
    
    Returns
    -------
    dict
        Dictionary with enriched location data (department, region, city, etc.)
    """
    if not city and (not lat or not lng):
        return {}
    
    try:
        if lat and lng:
            # Use reverse geocoding with GPS coordinates
            api_url = f"https://api-adresse.data.gouv.fr/reverse/?lon={lng}&lat={lat}&type=municipality"
        elif city:
            # Use city name search
            encoded_city = urlparse.quote(city)
            api_url = f"https://api-adresse.data.gouv.fr/search/?q={encoded_city}&type=municipality&limit=1"
        else:
            return {}
        
        # Make request to French API
        with urllib.request.urlopen(api_url, timeout=5) as response:
            data = json.loads(response.read().decode('utf-8'))
        
        if data.get('features') and len(data['features']) > 0:
            feature = data['features'][0]
            properties = feature.get('properties', {})
            
            result = {}
            
            # Extract city name if not provided
            if not city:
                result['city'] = properties.get('city') or properties.get('name')
            
            # Extract context information (format: "07, Ardèche, Auvergne-Rhône-Alpes")
            context = properties.get('context', '')
            if context:
                parts = [part.strip() for part in context.split(',')]
                if len(parts) >= 3:
                    result.update({
                        'department': parts[1],  # e.g., "Ardèche" 
                        'region': parts[2],      # e.g., "Auvergne-Rhône-Alpes"
                        'postcode': properties.get('postcode')
                    })
                elif len(parts) >= 2:
                    result.update({
                        'department': parts[1],
                        'postcode': properties.get('postcode')
                    })
            
            return result
        
    except Exception as e:
        identifier = city if city else f"GPS({lat},{lng})"
        print(f"Warning: Failed to enrich location data for '{identifier}': {e}")
    
    return {}


def parse_location_string(location_str: str, enrich_with_api: bool = True) -> Location:
    """Parse a location string into a structured Location object.
    
    Parameters
    ----------
    location_str : str
        Location string in format "City, Region, Country" or "City, Country"
    enrich_with_api : bool
        Whether to enrich missing data with French government API
    
    Returns
    -------
    Location
        Structured location object
    """
    if not location_str:
        return Location()
    
    parts = [part.strip() for part in location_str.split(',')]
    
    city = None
    department = None
    region = None
    country = None
    
    if len(parts) == 3:
        # Format: "City, Region, Country"
        city, region, country = parts[0], parts[1], parts[2]
    elif len(parts) == 2:
        # Format: "City, Country" (like "Vogüé, France")
        city, country = parts[0], parts[1]
    elif len(parts) == 1:
        # Format: "City"
        city = parts[0]
        country = "France"  # Assume France if not specified
    
    # Try to enrich missing data with French API if enabled
    if enrich_with_api and city and country and country.lower() in ['france', 'fr']:
        if not department or not region:
            enriched_data = enrich_location_with_french_api(city)
            if not department:
                department = enriched_data.get('department')
            if not region:
                region = enriched_data.get('region')
    
    return Location(
        city=city,
        department=department,
        region=region,
        country=country,
        full_address=location_str
    )


def scrape_listing_details(page, listing_url: str) -> Dict[str, Optional[str]]:
    """Scrape detailed information from an individual listing page.

    This function navigates to a listing's detail page and extracts additional
    information like number of guests, bedrooms, beds, bathrooms, and location.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The Playwright page instance.
    listing_url : str
        The URL of the individual listing to scrape.

    Returns
    -------
    dict
        A dictionary with detailed listing information.
    """
    details: Dict[str, Optional[str]] = {}

    try:
        # Navigate to the listing detail page
        page.goto(listing_url)
        page.wait_for_load_state('networkidle')
        # Wait for the page content to be fully loaded
        page.wait_for_load_state('domcontentloaded')
        page.wait_for_timeout(2000)  # Brief wait for dynamic content
        
        # Close translation popup if it appears
        try:
            translation_popup = page.query_selector('[role="dialog"][aria-label*="Traduction"]')
            if translation_popup:
                close_button = translation_popup.query_selector('button[aria-label="Fermer"], button[aria-label="Close"]')
                if close_button:
                    close_button.click()
                    page.wait_for_timeout(1000)  # Wait for popup to close
                    print("Closed translation popup")
        except Exception:
            pass

        # Extract number of guests, bedrooms, beds, bathrooms
        # Look for the accommodation details section
        accommodation_info = page.query_selector_all('[data-section-id="OVERVIEW_DEFAULT"]')

        # Try multiple selectors for accommodation details
        detail_selectors = [
            'li:has-text("voyageurs")', 'li:has-text("guests")',
            'li:has-text("chambres")', 'li:has-text("bedrooms")',
            'li:has-text("lits")', 'li:has-text("beds")',
            'li:has-text("salle")', 'li:has-text("bain")', 'li:has-text("bathroom")'
        ]

        # Get all text content from the page to parse accommodation details
        page_text = page.inner_text('body')

        # Parse guests
        guests_match = re.search(r'(\d+)\s*(?:voyageurs?|guests?)', page_text, re.IGNORECASE)
        if guests_match:
            details['guests'] = guests_match.group(1)

        # Parse bedrooms
        bedrooms_match = re.search(r'(\d+)\s*(?:chambres?|bedrooms?)', page_text, re.IGNORECASE)
        if bedrooms_match:
            details['bedrooms'] = bedrooms_match.group(1)

        # Parse beds
        beds_match = re.search(r'(\d+)\s*(?:lits?|beds?)', page_text, re.IGNORECASE)
        if beds_match:
            details['beds'] = beds_match.group(1)

        # Parse bathrooms (can be decimal like 1.5)
        bathrooms_match = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:salles?\s*de\s*bains?|bathrooms?)', page_text, re.IGNORECASE)
        if bathrooms_match:
            details['bathrooms'] = bathrooms_match.group(1).replace(",", ".")

        # Parse price from detail page (similar to main page logic)
        price_match = re.search(r"(\d[\d\s\xa0]*€)\s+pour", page_text, re.IGNORECASE)
        if price_match:
            amount = price_match.group(1).replace("\xa0", "").replace(" ", "").replace(" ", "")
            # Remove euro symbol for amount and leave it in currency
            amount = amount.replace("€", "")
            details["price"] = amount

        # Try to extract location from the "Où se situe le logement" section first
        try:
            location_div = page.query_selector('[data-section-id="LOCATION_DEFAULT"] section > div:nth-of-type(2)')
            if location_div:
                location_text = (location_div.inner_text() or "").strip()
                if location_text and not ("Se connecter ou s'inscrire" in location_text):
                    details["location"] = location_text
        except:
            pass
        
        # Alternative approach: look for location in text content  
        if not details.get('location'):
            # Search for location patterns in page text
            location_patterns = [
                r'Où se situe le logement.*?([A-Z][^,\n]+(?:,\s*[A-Z][^,\n]+)*(?:,\s*France)?)',
                r'situe.*?à\s+([A-Z][^,\n]+(?:,\s*[A-Z][^,\n]+)*)',
                r'([A-Z][a-zA-ZÀ-ÿ\-\s]+,\s*[A-Z][a-zA-ZÀ-ÿ\-\s]+,\s*France)'
            ]
            
            for pattern in location_patterns:
                location_match = re.search(pattern, page_text, re.MULTILINE | re.DOTALL)
                if location_match:
                    location_text = location_match.group(1).strip()
                    if not ("Se connecter ou s'inscrire" in location_text):
                        details['location'] = location_text
                        break

        # If still not found, try title and breadcrumb approach
        if not details.get('location'):
            location_selectors = [
                'h1', '[data-section-id="TITLE_DEFAULT"] h1',
                '[data-testid="listing-name"]', '.listing-name'
            ]

            for selector in location_selectors:
                location_element = page.query_selector(selector)
                if location_element:
                    title_text = location_element.inner_text()
                    # Extract location after "à" or "in"
                    location_match = re.search(r'(?:à|in)\s+([^,]+(?:,[^,]+)*)', title_text, re.IGNORECASE)
                    if location_match:
                        details['location'] = location_match.group(1).strip()
                        break

            # If location not found in title, try breadcrumb or other elements
            if not details.get('location'):
                breadcrumb_elements = page.query_selector_all('[data-testid="breadcrumb"] a, nav a')
                if breadcrumb_elements and len(breadcrumb_elements) > 1:
                    # Usually the location is in the second-to-last breadcrumb item
                    details['location'] = breadcrumb_elements[-2].inner_text()

        # Extract images from the detail page, focusing on HERO_DEFAULT section
        images = []
        
        # First try to get images from the HERO_DEFAULT section (main gallery)
        hero_section = page.query_selector('[data-section-id="HERO_DEFAULT"]')
        if hero_section:
            # Extract from picture/source elements with srcset in hero section
            source_elements = hero_section.query_selector_all('picture source[srcset]')
            for source in source_elements:
                srcset = source.get_attribute('srcset')
                if srcset and 'muscache.com/im/pictures/' in srcset:
                    # Extract the URL from srcset (format: "url 1x")
                    image_url = srcset.split(' ')[0]
                    images.append(image_url)
            
            # Also extract from img src in hero section
            img_elements = hero_section.query_selector_all('img')
            for img in img_elements:
                src = img.get_attribute('src')
                if src and 'muscache.com/im/pictures/' in src:
                    images.append(src)
        
        # If no images found in hero section, fallback to entire page
        if not images:
            source_elements = page.query_selector_all('picture source[srcset]')
            for source in source_elements:
                srcset = source.get_attribute('srcset')
                if srcset and 'muscache.com/im/pictures/' in srcset:
                    image_url = srcset.split(' ')[0]
                    images.append(image_url)
            
            img_elements = page.query_selector_all('img')
            for img in img_elements:
                src = img.get_attribute('src')
                if src and 'muscache.com/im/pictures/' in src:
                    images.append(src)
        
        # Remove duplicates while preserving order
        unique_images = []
        for img in images:
            if img not in unique_images:
                unique_images.append(img)
        
        details['images'] = unique_images

        # Extract amenities from AMENITIES_DEFAULT section (only visible ones)
        amenities = []
        try:
            amenities_section = page.query_selector('[data-section-id="AMENITIES_DEFAULT"]')
            if amenities_section:
                # Extract amenity text from div elements within the section
                # Look for div elements that contain amenity names
                amenity_divs = amenities_section.query_selector_all('div > div > div')
                for div in amenity_divs:
                    amenity_text = div.inner_text().strip()
                    # Filter out empty text, buttons, header text, and unavailable amenities
                    if (amenity_text and 
                        not amenity_text.startswith('Ce que propose') and
                        not amenity_text.startswith('What this place offers') and
                        not amenity_text.startswith('Afficher') and
                        not amenity_text.startswith('Show') and
                        not amenity_text.startswith('Indisponible') and
                        len(amenity_text) > 1 and
                        amenity_text not in [' ', '\n', '\t']):
                        amenities.append(amenity_text)
        except Exception:
            pass
        
        # Remove duplicates while preserving order
        unique_amenities = []
        for amenity in amenities:
            if amenity not in unique_amenities:
                unique_amenities.append(amenity)
        
        details['amenities'] = unique_amenities

        # --- LOCATION_DEFAULT / Google Maps link ---
        try:
            loc_section = page.query_selector('[data-section-id="LOCATION_DEFAULT"]')
            if loc_section:
                loc_section.scroll_into_view_if_needed()
                # Wait longer for the maps section to load
                page.wait_for_timeout(1000)

                # Try multiple approaches to find GPS coordinates
                lat = lng = None
                
                # Approach 1: Look for Google Maps link
                try:
                    a = page.wait_for_selector(
                        '[data-section-id="LOCATION_DEFAULT"] a[href*="google.com/maps"]',
                        timeout=8000  # Increase timeout
                    )
                    page.wait_for_timeout(2000)
                    if a:
                        href = a.get_attribute('href') or ""
                        # Ex: .../@44.45739,4.41401,14z...
                        m = re.search(r'@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)', href)
                        # Ex: ...?destination=44.45739,4.41401... ou ...?query=44.45739,4.41401...
                        if not m:
                            m = re.search(r'(?:destination|query)=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)', href)
                        if m:
                            lat, lng = m.group(1), m.group(2)
                        else:
                            # Last resort: first two numeric values in the link
                            nums = re.findall(r'-?\d+(?:\.\d+)?', href)
                            if len(nums) >= 2:
                                lat, lng = nums[0], nums[1]
                except Exception:
                    pass
                
                # Approach 2: Look for any link with coordinates in the location section
                if not lat or not lng:
                    try:
                        all_links = loc_section.query_selector_all('a[href]')
                        for link in all_links:
                            href = link.get_attribute('href') or ""
                            if 'maps' in href.lower() or 'google' in href.lower():
                                # Try to extract coordinates from any maps-related link
                                nums = re.findall(r'-?\d+\.\d+', href)
                                if len(nums) >= 2:
                                    lat, lng = nums[0], nums[1]
                                    break
                    except Exception:
                        pass

                if lat and lng:
                    details['latitude'] = str(lat)
                    details['longitude'] = str(lng)
        except Exception as e:
            print(f"Warning: Failed to extract GPS coordinates: {e}")
            pass

    except Exception as e:
        # If any error occurs, return empty details to avoid crashing
        print(f"Error scraping details for {listing_url}: {e}")
        pass

    return details


def scrape_listings_from_page(page, fetch_details: bool = False) -> List[Listing]:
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
    all_cards = page.query_selector_all('[itemprop="itemListElement"]')
    cards = []
    for card in all_cards:
        # Skip cards that are in carousel/recommendation sections
        closest_carousel = card.evaluate('el => el.closest("[data-testid=\\"content-scroller\\"], .carousel")')
        carousel_parent = card.evaluate('el => el.closest("div").querySelector("h2") && el.closest("div").querySelector("h2").textContent')

        # Skip if it's in a recommendation carousel (contains words like "Disponibles", "Recommandations", etc.)
        if closest_carousel or (carousel_parent and any(word in carousel_parent.lower() for word in ['disponibles', 'recommandations', 'plus', 'autres', 'suggestions'])):
            continue
        cards.append(card)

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

            # Extract images from the listing card - simple approach
            images = []
            
            # Extract from picture/source elements with srcset
            source_elements = card.query_selector_all('picture source[srcset]')
            for source in source_elements:
                srcset = source.get_attribute('srcset')
                if srcset and 'muscache.com/im/pictures/' in srcset:
                    # Extract the URL from srcset (format: "url 1x")
                    image_url = srcset.split(' ')[0]
                    images.append(image_url)
            
            # Also extract from img src as fallback
            img_elements = card.query_selector_all('img')
            for img in img_elements:
                src = img.get_attribute('src')
                if src and 'muscache.com/im/pictures/' in src:
                    images.append(src)

            # Remove duplicates while preserving order
            unique_images = []
            for img in images:
                if img not in unique_images:
                    unique_images.append(img)

            # Check for guest favorite badge
            guest_favorite = False
            # Look for "Coup de cœur voyageurs" text in the card
            if "Coup de cœur voyageurs" in text or "Coup de coeur voyageurs" in text:
                guest_favorite = True
            else:
                # Also check for specific badge elements
                badge_elements = card.query_selector_all('span:has-text("Coup de cœur"), span:has-text("Coup de coeur"), [style*="formatted-badge"]')
                for badge in badge_elements:
                    badge_text = badge.inner_text().lower()
                    if "coup de" in badge_text and "voyageurs" in badge_text:
                        guest_favorite = True
                        break

            # Check for superhost badge
            superhost = False
            # Look for "Superhôte" text in the card
            if "Superhôte" in text or "Superhost" in text:
                superhost = True
            else:
                # Also check for specific badge elements or SVG icons
                superhost_elements = card.query_selector_all('span:has-text("Superhôte"), span:has-text("Superhost"), [aria-label*="Superhôte"], [aria-label*="Superhost"]')
                if superhost_elements:
                    superhost = True

            # Initialize detail fields
            guests = None
            bedrooms = None
            beds = None
            bathrooms = None
            location = None
            amenities = None

            # Fetch detailed information if requested
            if fetch_details and url:
                full_url = f"https://{url}" if url else None
                if full_url:
                    details = scrape_listing_details(page, full_url)
                    guests = int(details['guests']) if details.get('guests') else None
                    bedrooms = int(details['bedrooms']) if details.get('bedrooms') else None
                    beds = int(details['beds']) if details.get('beds') else None
                    bathrooms = float(details['bathrooms']) if details.get('bathrooms') else None
                    amenities = details.get('amenities')
                    
                    # Create Location object from scraped data
                    if details.get('location') or (details.get('latitude') and details.get('longitude')):
                        # Get GPS coordinates if available
                        lat = details.get('latitude')
                        lng = details.get('longitude')
                        
                        # Create structured location object with API enrichment
                        if details.get('location'):
                            location = parse_location_string(details['location'], enrich_with_api=True)
                        else:
                            location = Location()
                        
                        # Set GPS coordinates
                        if lat and lng:
                            location.latitude = float(lat)
                            location.longitude = float(lng)
                        
                        # If we have GPS but no detailed location info, try reverse geocoding
                        if lat and lng and (not location.city or not location.department):
                            enriched_data = enrich_location_with_french_api(lat=lat, lng=lng)
                            if not location.city and enriched_data.get('city'):
                                location.city = enriched_data['city']
                            if not location.department and enriched_data.get('department'):
                                location.department = enriched_data['department']
                            if not location.region and enriched_data.get('region'):
                                location.region = enriched_data['region']
                            if not location.country:
                                location.country = "France"
                    else:
                        location = None

            listings.append(
                Listing(
                    id=listing_id,
                    title=title,
                    url=f"https://{url}" if url else None,
                    price=price,
                    rating=rating,
                    reviewsCount=reviews,
                    guests=guests,
                    bedrooms=bedrooms,
                    beds=beds,
                    bathrooms=bathrooms,
                    location=location,
                    images=unique_images,
                    guestFavorite=guest_favorite,
                    superhost=superhost,
                    amenities=amenities,
                )
            )
        except Exception:
            # Ignore any listing that fails to parse to avoid crashing the run
            continue
    return listings


def scrape_all_pages(page, max_pages: int = 100, fetch_details: bool = False) -> List[Listing]:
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
        all_listings.extend(scrape_listings_from_page(page, fetch_details))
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


def run_scraper(
        url: str,
        output: str,
        headless: bool,
        max_pages: int,
        geoip: bool = False,
        proxy: Optional[str] = None,
        fetch_details: bool = False,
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
        output_data = {
            "scraped_at": datetime.datetime.now().isoformat(),
            "search_url": canonical_url,
            "count": len(listings),
            "listings": [asdict(lst) for lst in listings],
        }
        with open(output, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        print(f"Saved {len(listings)} listings to {output}")
        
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
                        output_data["listings"] = [asdict(lst) for lst in listings]
                        output_data["last_updated"] = datetime.datetime.now().isoformat()
                        with open(output, "w", encoding="utf-8") as f:
                            json.dump(output_data, f, ensure_ascii=False, indent=2)
                        print(f"  -> Updated and saved (guests: {listing.guests}, bedrooms: {listing.bedrooms}, beds: {listing.beds}, bathrooms: {listing.bathrooms})")
                        
                    except Exception as e:
                        print(f"Error processing listing {listing.title}: {e}")
                        continue
        # Close the context explicitly.  The browser will be closed when
        # exiting the Camoufox context manager.
        context.close()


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
    parser.add_argument(
        "--details",
        action="store_true",
        help="Fetch detailed information for each listing (guests, bedrooms, beds, bathrooms, location). This makes scraping significantly slower.",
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
            fetch_details=args.details,
        )
    except Exception as exc:
        # If anything goes wrong, try to preserve any partial results that may exist
        try:
            # Try to read existing results file to preserve any data already collected
            with open(args.output, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
                # Add error information to existing data
                existing_data["error"] = str(exc)
                existing_data["interrupted_at"] = datetime.datetime.now().isoformat()
                # Write back the preserved data with error info
                with open(args.output, "w", encoding="utf-8") as f_out:
                    json.dump(existing_data, f_out, ensure_ascii=False, indent=2)
                print(f"Script interrupted. Preserved {existing_data.get('count', 0)} listings in {args.output}")
        except:
            # If reading existing file fails, write minimal error file
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump({"scraped_at": datetime.datetime.now().isoformat(), "search_url": args.url, "count": 0, "listings": [], "error": str(exc)}, f, ensure_ascii=False, indent=2)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())