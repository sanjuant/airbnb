"""Scraper for individual search result pages."""

import re
from typing import List, Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from ..models.listing import Listing, Location
from ..parsers.text_parser import parse_listing_element, clean_text
from ..parsers.location_parser import parse_location_string, enrich_location_with_french_api
from .detail_scraper import scrape_listing_details


def normalize_image_url(url: str, width: int = 480) -> str:
    """Normalize image URL to use a specific width and remove duplicates.
    
    Parameters
    ----------
    url : str
        The original image URL
    width : int
        The desired width (default: 480)
        
    Returns
    -------
    str
        Normalized URL with im_w parameter set to the specified width
    """
    if not url or 'muscache.com/im/pictures/' not in url:
        return url
    
    # Parse the URL
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query)
    
    # Set the width parameter
    query_params['im_w'] = [str(width)]
    
    # Remove other size-related parameters that might cause duplicates
    params_to_remove = ['im_h', 'im_q']
    for param in params_to_remove:
        query_params.pop(param, None)
    
    # Reconstruct the URL
    new_query = urlencode(query_params, doseq=True)
    new_parsed = parsed._replace(query=new_query)
    
    return urlunparse(new_parsed)


def scrape_listings_from_page(page, fetch_details: bool = False, max_retries: int = 5, restart_browser_callback=None) -> List[Listing]:
    """Scrape listing information from the currently loaded search page.

    This function locates each search result card using the ``itemprop``
    attribute and extracts ID, title and URL from the embedded meta tags.  It
    then inspects the card's inner text to infer price, rating and review
    count.  If a listing cannot be parsed it is silently skipped.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The currently loaded Playwright page.
    fetch_details : bool
        Whether to fetch detailed information for each listing.
    max_retries : int
        Maximum number of retries if price extraction fails.
    restart_browser_callback : callable, optional
        Function to call to restart the browser session if needed.

    Returns
    -------
    list of Listing
        All listings found on the page.
    """
    for attempt in range(max_retries + 1):
        listings: List[Listing] = []
        all_cards = page.query_selector_all('[itemprop="itemListElement"]')
        cards = []
        no_price_count = 0
        
        # Filter out carousel/recommendation sections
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
                title = clean_text(name_meta.get_attribute('content')) if name_meta else None
                
                # Derive ID from the URL (the /rooms/<id> path)
                listing_id: Optional[str] = None
                if url:
                    match = re.search(r"/rooms/(\d+)", url)
                    if match:
                        listing_id = match.group(1)
                
                # Parse details from inner text
                text = clean_text(card.inner_text())
                info = parse_listing_element(text)
                
                # Check if price extraction failed
                if not info.get("price"):
                    no_price_count += 1
                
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

                # Normalize images to 480px width and remove duplicates based on base URL
                normalized_images = {}
                for img in images:
                    normalized_url = normalize_image_url(img, width=480)
                    # Use the base path as key to avoid duplicates of same image with different sizes
                    base_path = normalized_url.split('?')[0] if '?' in normalized_url else normalized_url
                    if base_path not in normalized_images:
                        normalized_images[base_path] = normalized_url
                
                unique_images = list(normalized_images.values())

                # Check for guest favorite badge
                guest_favorite = False
                # Look for "Coup de cœur voyageurs" text in the card
                if "Coup de cœur voyageurs" in text or "Coup de coeur voyageurs" in text:
                    guest_favorite = True
                else:
                    # Also check for specific badge elements
                    badge_elements = card.query_selector_all('span:has-text("Coup de cœur"), span:has-text("Coup de coeur"), [style*="formatted-badge"]')
                    for badge in badge_elements:
                        badge_text = clean_text(badge.inner_text()).lower()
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
        
        # Check if we need to retry due to many listings without prices
        if no_price_count > len(cards) // 2 and attempt < max_retries:  # More than half the listings have no price
            print(f"  -> Found {no_price_count}/{len(cards)} listings without prices (attempt {attempt + 1}/{max_retries + 1})")
            
            if restart_browser_callback:
                # Restart browser session completely
                print(f"  -> Restarting browser session to fix price display...")
                current_url = page.url  # Save the URL before restarting
                page = restart_browser_callback(current_url)
                if not page:
                    print(f"  -> Failed to restart browser, stopping retries")
                    break
            else:
                # Fallback: just renavigating to current URL
                print(f"  -> Renavigating to page to fix price display...")
                current_url = page.url
                page.goto(current_url, wait_until='networkidle')
                page.wait_for_timeout(3000)
            
            continue  # Try again
        else:
            # Either acceptable number of prices or we've exhausted retries
            if no_price_count > 0:
                print(f"  -> Warning: {no_price_count}/{len(cards)} listings still without prices after {attempt + 1} attempts")
            break  # Exit retry loop
    
    return listings