"""Scraper for individual listing detail pages."""

import re
from typing import Dict, Optional
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from ..parsers.text_parser import clean_text
from ..utils.image_utils import normalize_image_url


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

        # Get all text content from the page to parse accommodation details
        page_text = clean_text(page.inner_text('body'))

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
        price_match = re.search(r"(\d[\d\s\xa0]*€)[\s\xa0]+pour[\s\xa0]\d+[\s\xa0]nuits", page_text, re.IGNORECASE)
        if price_match:
            amount = price_match.group(1).replace("\xa0", "").replace(" ", "").replace(" ", "")
            # Remove euro symbol for amount and leave it in currency
            amount = amount.replace("€", "")
            details["price"] = amount

        # Try to extract location from the "Où se situe le logement" section first
        try:
            location_div = page.query_selector('[data-section-id="LOCATION_DEFAULT"] section > div:nth-of-type(2)')
            if location_div:
                location_text = clean_text(location_div.inner_text() or "")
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
                    location_text = clean_text(location_match.group(1))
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
                    title_text = clean_text(location_element.inner_text())
                    # Extract location after "à" or "in"
                    location_match = re.search(r'(?:à|in)\s+([^,]+(?:,[^,]+)*)', title_text, re.IGNORECASE)
                    if location_match:
                        details['location'] = clean_text(location_match.group(1))
                        break

            # If location not found in title, try breadcrumb or other elements
            if not details.get('location'):
                breadcrumb_elements = page.query_selector_all('[data-testid="breadcrumb"] a, nav a')
                if breadcrumb_elements and len(breadcrumb_elements) > 1:
                    # Usually the location is in the second-to-last breadcrumb item
                    details['location'] = clean_text(breadcrumb_elements[-2].inner_text())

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
        
        # Normalize images to 480px width and remove duplicates based on base URL
        normalized_images = {}
        for img in images:
            normalized_url = normalize_image_url(img, width=480)
            # Use the base path as key to avoid duplicates of same image with different sizes
            base_path = normalized_url.split('?')[0] if '?' in normalized_url else normalized_url
            if base_path not in normalized_images:
                normalized_images[base_path] = normalized_url
        
        unique_images = list(normalized_images.values())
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
                    amenity_text = clean_text(div.inner_text())
                    # Filter out empty text, buttons, header text, and unavailable amenities
                    if (amenity_text and 
                        not amenity_text.startswith('Ce que propose') and
                        not amenity_text.startswith('What this place offers') and
                        not amenity_text.startswith('Afficher') and
                        not amenity_text.startswith('Show') and
                        not amenity_text.startswith('Indisponible') and
                        len(amenity_text) > 1):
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