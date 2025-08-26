"""Location parsing and enrichment utilities."""

import json
import urllib.parse as urlparse
import urllib.request
from typing import Dict, Optional

from ..models.listing import Location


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
    
    # Always try to enrich with French API for France to get accurate department/region data
    if enrich_with_api and city and country and country.lower() in ['france', 'fr']:
        enriched_data = enrich_location_with_french_api(city)
        # Always use API data for department (more reliable)
        if enriched_data.get('department'):
            department = enriched_data.get('department')
        # Use API data for region to ensure consistent formatting (with hyphens)
        if enriched_data.get('region'):
            region = enriched_data.get('region')
    
    return Location(
        city=city,
        department=department,
        region=region,
        country=country,
        full_address=location_str
    )