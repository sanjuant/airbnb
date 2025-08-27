"""SQLAlchemy models for Airbnb scraper database."""

from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Float, Integer, String, Text, 
    ForeignKey, Table, UniqueConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()

# Association table for many-to-many relationship between listings and amenities
listing_amenities = Table(
    'listing_amenities',
    Base.metadata,
    Column('listing_id', String, ForeignKey('listings.id'), primary_key=True),
    Column('amenity_id', Integer, ForeignKey('amenities.id'), primary_key=True)
)


class ScrapingSession(Base):
    """Represents a scraping session with metadata."""
    
    __tablename__ = 'scraping_sessions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    search_url = Column(Text, nullable=False)
    scraped_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    count = Column(Integer)
    last_updated = Column(DateTime)
    error = Column(Text)
    interrupted_at = Column(DateTime)
    
    # Relationships
    listings = relationship("Listing", back_populates="session", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ScrapingSession(id={self.id}, scraped_at={self.scraped_at}, count={self.count})>"


class Listing(Base):
    """Represents an Airbnb listing."""
    
    __tablename__ = 'listings'
    
    id = Column(String, primary_key=True)
    session_id = Column(Integer, ForeignKey('scraping_sessions.id'), nullable=False)
    title = Column(Text)
    url = Column(Text)
    price_amount = Column(Float)
    price_min = Column(Float)
    price_max = Column(Float)
    price_currency = Column(String(3), default='EUR')
    price_per = Column(String(20), default='total')
    rating = Column(Float)
    reviews_count = Column(Integer)
    guests = Column(Integer)
    bedrooms = Column(Integer)
    beds = Column(Integer)
    bathrooms = Column(Float)
    guest_favorite = Column(Boolean, default=False)
    superhost = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    session = relationship("ScrapingSession", back_populates="listings")
    location = relationship("Location", back_populates="listing", cascade="all, delete-orphan", uselist=False)
    images = relationship("Image", back_populates="listing", cascade="all, delete-orphan")
    amenities = relationship("Amenity", secondary=listing_amenities, back_populates="listings")
    
    def __repr__(self):
        return f"<Listing(id={self.id}, title={self.title[:50]}...)>"


class Location(Base):
    """Represents location information for a listing."""
    
    __tablename__ = 'locations'
    
    listing_id = Column(String, ForeignKey('listings.id'), primary_key=True)
    city = Column(String(100))
    department = Column(String(100))
    region = Column(String(100))
    country = Column(String(100))
    full_address = Column(Text)
    latitude = Column(Float)
    longitude = Column(Float)
    
    # Relationships
    listing = relationship("Listing", back_populates="location")
    
    def __repr__(self):
        return f"<Location(listing_id={self.listing_id}, city={self.city}, country={self.country})>"


class Image(Base):
    """Represents an image URL for a listing."""
    
    __tablename__ = 'images'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    listing_id = Column(String, ForeignKey('listings.id'), nullable=False)
    url = Column(Text, nullable=False)
    order_index = Column(Integer, default=0)
    
    # Relationships
    listing = relationship("Listing", back_populates="images")
    
    # Ensure unique combination of listing_id and order_index
    __table_args__ = (UniqueConstraint('listing_id', 'order_index', name='unique_listing_image_order'),)
    
    def __repr__(self):
        return f"<Image(id={self.id}, listing_id={self.listing_id}, order={self.order_index})>"


class Amenity(Base):
    """Represents an amenity that can be associated with listings."""
    
    __tablename__ = 'amenities'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), unique=True, nullable=False)
    
    # Relationships
    listings = relationship("Listing", secondary=listing_amenities, back_populates="amenities")
    
    def __repr__(self):
        return f"<Amenity(id={self.id}, name={self.name})>"


# Legacy table for backward compatibility if needed
class ListingAmenity(Base):
    """Legacy table for listing-amenity relationships (if direct access needed)."""
    
    __tablename__ = 'listing_amenities_legacy'
    
    listing_id = Column(String, ForeignKey('listings.id'), primary_key=True)
    amenity_id = Column(Integer, ForeignKey('amenities.id'), primary_key=True)
    
    def __repr__(self):
        return f"<ListingAmenity(listing_id={self.listing_id}, amenity_id={self.amenity_id})>"