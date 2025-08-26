"""URL normalization utilities for Airbnb search URLs."""

from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from typing import Dict, Optional, List, Any


def normalize_airbnb_url(url: str) -> str:
    """Normalize an Airbnb search URL to a canonical format.
    
    This function extracts the essential search parameters and rebuilds the URL
    in a consistent format, removing unnecessary parameters and standardizing
    parameter names and values.
    
    Parameters
    ----------
    url : str
        The original Airbnb search URL to normalize
        
    Returns
    -------
    str
        The normalized URL with standardized parameters
    """
    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=False)
    
    # Parameters to keep and normalize
    normalized_params = {}
    
    # Location and search parameters
    if 'place_id' in params:
        normalized_params['place_id'] = params['place_id'][0]
    if 'query' in params:
        normalized_params['query'] = params['query'][0]
    
    # Date parameters
    if 'checkin' in params:
        normalized_params['checkin'] = params['checkin'][0]
    if 'checkout' in params:
        normalized_params['checkout'] = params['checkout'][0]
    if 'date_picker_type' in params:
        normalized_params['date_picker_type'] = params['date_picker_type'][0]
    
    # Guest parameters
    if 'adults' in params:
        normalized_params['adults'] = params['adults'][0]
    if 'children' in params:
        normalized_params['children'] = params['children'][0]
    if 'infants' in params:
        normalized_params['infants'] = params['infants'][0]
    if 'guests' in params:
        normalized_params['guests'] = params['guests'][0]
    
    # Price filters
    if 'price_min' in params:
        normalized_params['price_min'] = params['price_min'][0]
    if 'price_max' in params:
        normalized_params['price_max'] = params['price_max'][0]
    if 'price_filter_input_type' in params:
        normalized_params['price_filter_input_type'] = params['price_filter_input_type'][0]
    if 'price_filter_num_nights' in params:
        normalized_params['price_filter_num_nights'] = params['price_filter_num_nights'][0]
    
    # Room and accommodation filters
    if 'room_types[]' in params or 'room_types' in params:
        room_types = params.get('room_types[]', params.get('room_types', []))
        for room_type in room_types:
            normalized_params.setdefault('room_types[]', []).append(room_type)
    
    if 'min_bedrooms' in params:
        normalized_params['min_bedrooms'] = params['min_bedrooms'][0]
    if 'min_beds' in params:
        normalized_params['min_beds'] = params['min_beds'][0]
    if 'min_bathrooms' in params:
        normalized_params['min_bathrooms'] = params['min_bathrooms'][0]
    
    # Amenities - handle both formats
    amenities = []
    if 'amenities[]' in params:
        amenities.extend(params['amenities[]'])
    if 'amenities' in params:
        amenities.extend(params['amenities'])
    
    if amenities:
        # Remove duplicates while preserving order
        unique_amenities = []
        for amenity in amenities:
            if amenity not in unique_amenities:
                unique_amenities.append(amenity)
        normalized_params['amenities[]'] = unique_amenities
    
    # Map parameters
    if 'ne_lat' in params:
        normalized_params['ne_lat'] = params['ne_lat'][0]
    if 'ne_lng' in params:
        normalized_params['ne_lng'] = params['ne_lng'][0]
    if 'sw_lat' in params:
        normalized_params['sw_lat'] = params['sw_lat'][0]
    if 'sw_lng' in params:
        normalized_params['sw_lng'] = params['sw_lng'][0]
    if 'zoom' in params:
        normalized_params['zoom'] = params['zoom'][0]
    elif 'zoom_level' in params:
        normalized_params['zoom'] = params['zoom_level'][0]
    
    # Essential Airbnb parameters
    normalized_params['search_by_map'] = 'true'
    normalized_params['search_type'] = 'filter_change'
    normalized_params['search_mode'] = 'regular_search'
    normalized_params['channel'] = 'EXPLORE'
    normalized_params['source'] = 'structured_search_input_header'
    
    # Refinement paths - always include homes
    normalized_params['refinement_paths[]'] = '/homes'
    
    # Monthly parameters if present
    if 'monthly_start_date' in params:
        normalized_params['monthly_start_date'] = params['monthly_start_date'][0]
    if 'monthly_length' in params:
        normalized_params['monthly_length'] = params['monthly_length'][0]
    if 'monthly_end_date' in params:
        normalized_params['monthly_end_date'] = params['monthly_end_date'][0]
    
    # Flexible trip lengths
    if 'flexible_trip_lengths[]' in params:
        normalized_params['flexible_trip_lengths[]'] = params['flexible_trip_lengths[]'][0]
    elif 'flexible_trip_lengths' in params:
        normalized_params['flexible_trip_lengths[]'] = params['flexible_trip_lengths'][0]
    
    # Build normalized query string
    # Handle array parameters properly
    query_parts = []
    for key, value in sorted(normalized_params.items()):
        if isinstance(value, list):
            for v in value:
                query_parts.append(f"{key}={v}")
        else:
            query_parts.append(f"{key}={value}")
    
    normalized_query = '&'.join(query_parts)
    
    # Rebuild URL with normalized parameters
    normalized_url = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        normalized_query,
        parsed.fragment
    ))
    
    return normalized_url


def extract_search_filters(url: str) -> Dict[str, Any]:
    """Extract search filters from an Airbnb URL for analysis.
    
    Parameters
    ----------
    url : str
        The Airbnb search URL
        
    Returns
    -------
    dict
        Dictionary containing extracted filters
    """
    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=False)
    
    filters = {}
    
    # Location
    if 'query' in params:
        filters['location'] = params['query'][0]
    
    # Dates
    if 'checkin' in params and 'checkout' in params:
        filters['checkin'] = params['checkin'][0]
        filters['checkout'] = params['checkout'][0]
    
    # Guests
    guests_info = {}
    if 'adults' in params:
        guests_info['adults'] = int(params['adults'][0])
    if 'children' in params:
        guests_info['children'] = int(params['children'][0])
    if 'infants' in params:
        guests_info['infants'] = int(params['infants'][0])
    if guests_info:
        filters['guests'] = guests_info
    
    # Price range
    if 'price_min' in params or 'price_max' in params:
        price_range = {}
        if 'price_min' in params:
            price_range['min'] = int(params['price_min'][0])
        if 'price_max' in params:
            price_range['max'] = int(params['price_max'][0])
        filters['price_range'] = price_range
    
    # Accommodation filters
    accommodation = {}
    if 'min_bedrooms' in params:
        accommodation['min_bedrooms'] = int(params['min_bedrooms'][0])
    if 'min_beds' in params:
        accommodation['min_beds'] = int(params['min_beds'][0])
    if 'min_bathrooms' in params:
        accommodation['min_bathrooms'] = float(params['min_bathrooms'][0])
    if accommodation:
        filters['accommodation'] = accommodation
    
    # Amenities
    amenities = []
    if 'amenities[]' in params:
        amenities.extend(params['amenities[]'])
    if 'amenities' in params:
        amenities.extend(params['amenities'])
    if amenities:
        filters['amenities'] = [int(a) for a in amenities]
    
    # Map bounds
    if all(param in params for param in ['ne_lat', 'ne_lng', 'sw_lat', 'sw_lng']):
        filters['map_bounds'] = {
            'ne_lat': float(params['ne_lat'][0]),
            'ne_lng': float(params['ne_lng'][0]),
            'sw_lat': float(params['sw_lat'][0]),
            'sw_lng': float(params['sw_lng'][0])
        }
        if 'zoom' in params:
            filters['map_bounds']['zoom'] = float(params['zoom'][0])
        elif 'zoom_level' in params:
            filters['map_bounds']['zoom'] = float(params['zoom_level'][0])
    
    return filters


if __name__ == "__main__":
    # Test with the provided URLs
    test_url1 = "https://www.airbnb.fr/s/France/homes?refinement_paths[]=%2Fhomes&checkin=2026-07-25&checkout=2026-08-01&date_picker_type=calendar&adults=4&guests=1&search_type=filter_change&flexible_trip_lengths[]=one_week&monthly_start_date=2025-09-01&monthly_length=3&monthly_end_date=2025-12-01&price_filter_input_type=2&price_filter_num_nights=7&channel=EXPLORE&zoom_level=8.922998106810008&acp_id=9f6ca1c7-be74-42c1-9a76-34375094d13c&source=structured_search_input_header&place_id=ChIJMVd4MymgVA0R99lHx5Y__Ws&query=France&search_mode=regular_search&ne_lat=44.1357648045522&ne_lng=0.2696710340570405&sw_lat=42.747512893000874&sw_lng=-1.4966790718192726&zoom=8.922998106810008&search_by_map=true&children=2&infants=1&amenities[]=7&amenities[]=5&selected_filter_order[]=amenities%3A7&selected_filter_order[]=amenities%3A5&selected_filter_order[]=price_min%3A1000&selected_filter_order[]=price_max%3A2000&selected_filter_order[]=room_types%3AEntire home%2Fapt&selected_filter_order[]=min_bedrooms%3A2&selected_filter_order[]=min_beds%3A3&selected_filter_order[]=min_bathrooms%3A2&update_selected_filters=true&price_min=1000&price_max=2000&room_types[]=Entire home%2Fapt&min_bedrooms=2&min_beds=3&min_bathrooms=2&pagination_search=true"
    
    test_url2 = "https://www.airbnb.fr/s/France/homes?place_id=ChIJMVd4MymgVA0R99lHx5Y__Ws&refinement_paths%5B%5D=%2Fhomes&checkin=2026-08-03&checkout=2026-08-04&date_picker_type=calendar&adults=4&children=2&infants=1&guests=6&search_type=user_map_move&query=France&flexible_trip_lengths%5B%5D=one_week&monthly_start_date=2025-09-01&monthly_length=3&monthly_end_date=2025-12-01&search_mode=regular_search&price_filter_input_type=2&price_filter_num_nights=1&channel=EXPLORE&source=structured_search_input_header&ne_lat=44.22260127489657&ne_lng=0.024056135411569812&sw_lat=42.79074457328136&sw_lng=-1.6796014934015489&zoom=9.086038238177807&zoom_level=9.086038238177807&search_by_map=true"
    
    print("Original URL 1:")
    print(test_url1)
    print("\nNormalized URL 1:")
    print(normalize_airbnb_url(test_url1))
    print("\nExtracted filters 1:")
    print(extract_search_filters(test_url1))
    
    print("\n" + "="*100 + "\n")
    
    print("Original URL 2:")
    print(test_url2)
    print("\nNormalized URL 2:")
    print(normalize_airbnb_url(test_url2))
    print("\nExtracted filters 2:")
    print(extract_search_filters(test_url2))