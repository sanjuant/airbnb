"""Data models for Airbnb listings and locations."""

from dataclasses import dataclass
from typing import Dict, List, Optional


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