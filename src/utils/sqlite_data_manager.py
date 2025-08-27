"""SQLite-based data manager for saving scraper results to database."""

import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ..database import (
    initialize_database, session_scope, 
    ScrapingSession, Listing as DBListing, Location as DBLocation, 
    Image, Amenity, DatabaseManager
)
from sqlalchemy import or_
from ..models.listing import Listing, Location
from .data_manager import DataManager


class SQLiteDataManager(DataManager):
    """Handles saving, loading, and updating of scraper data in SQLite database."""
    
    def __init__(self, database_path: str = "airbnb_data.db"):
        """Initialize SQLiteDataManager with database path.
        
        Parameters
        ----------
        database_path : str
            Path to the SQLite database file.
        """
        # Initialize parent with a dummy path (we won't use JSON functionality)
        super().__init__("dummy.json")
        
        self.database_path = Path(database_path)
        self.db_manager = initialize_database(str(database_path))
        self._current_session_id: Optional[int] = None
    
    def create_scraping_session(self, search_url: str) -> int:
        """Create a new scraping session in the database.
        
        Parameters
        ----------
        search_url : str
            The search URL that was scraped.
            
        Returns
        -------
        int
            The ID of the created scraping session.
        """
        with session_scope() as session:
            scraping_session = ScrapingSession(
                search_url=search_url,
                scraped_at=datetime.datetime.now()
            )
            session.add(scraping_session)
            session.flush()  # Get the ID before commit
            self._current_session_id = scraping_session.id
            return scraping_session.id
    
    def _get_or_create_amenity(self, session, amenity_name: str) -> Amenity:
        """Get existing amenity or create new one.
        
        Parameters
        ----------
        session : Session
            SQLAlchemy session.
        amenity_name : str
            Name of the amenity.
            
        Returns
        -------
        Amenity
            The amenity object.
        """
        amenity = session.query(Amenity).filter(Amenity.name == amenity_name).first()
        if not amenity:
            amenity = Amenity(name=amenity_name)
            session.add(amenity)
            session.flush()  # Get ID immediately
        return amenity
    
    def _update_price_with_tracking(self, db_listing: DBListing, new_price_amount: float) -> None:
        """Update price and track min/max values.
        
        Parameters
        ----------
        db_listing : DBListing
            The database listing to update.
        new_price_amount : float
            The new price amount.
        """
        # Update current price
        db_listing.price_amount = new_price_amount
        
        # Update min price if new price is lower or if min is not set
        if db_listing.price_min is None or new_price_amount < db_listing.price_min:
            db_listing.price_min = new_price_amount
            
        # Update max price if new price is higher or if max is not set
        if db_listing.price_max is None or new_price_amount > db_listing.price_max:
            db_listing.price_max = new_price_amount
    
    def _convert_listing_to_db(self, listing: Listing, session_id: int) -> DBListing:
        """Convert a Listing object to database model.
        
        Parameters
        ----------
        listing : Listing
            The listing object to convert.
        session_id : int
            The scraping session ID.
            
        Returns
        -------
        DBListing
            The database listing object.
        """
        # Extract price information
        price_amount = None
        price_currency = "EUR"
        price_per = "total"
        
        if listing.price:
            try:
                # Remove spaces and convert to float
                amount_str = listing.price.get("amount", "").replace(" ", "").replace(",", ".")
                if amount_str:
                    price_amount = float(amount_str)
            except (ValueError, AttributeError):
                pass
            price_currency = listing.price.get("currency", "EUR")
            price_per = listing.price.get("per", "total")
        
        return DBListing(
            id=listing.id,
            session_id=session_id,
            title=listing.title,
            url=listing.url,
            price_amount=price_amount,
            price_min=price_amount,  # Initialize with current price
            price_max=price_amount,  # Initialize with current price
            price_currency=price_currency,
            price_per=price_per,
            rating=listing.rating,
            reviews_count=listing.reviewsCount,
            guests=listing.guests,
            bedrooms=listing.bedrooms,
            beds=listing.beds,
            bathrooms=listing.bathrooms,
            guest_favorite=listing.guestFavorite or False,
            superhost=listing.superhost or False
        )
    
    def _save_listing_location(self, session, listing: Listing, db_listing: DBListing) -> None:
        """Save or update location information for a listing.
        
        Parameters
        ----------
        session : Session
            SQLAlchemy session.
        listing : Listing
            The original listing object.
        db_listing : DBListing
            The database listing object.
        """
        if listing.location:
            # Check if location already exists
            existing_location = session.query(DBLocation).filter(
                DBLocation.listing_id == db_listing.id
            ).first()
            
            if existing_location:
                # Update existing location
                existing_location.city = listing.location.city or existing_location.city
                existing_location.department = listing.location.department or existing_location.department
                existing_location.region = listing.location.region or existing_location.region
                existing_location.country = listing.location.country or existing_location.country
                existing_location.full_address = listing.location.full_address or existing_location.full_address
                existing_location.latitude = listing.location.latitude or existing_location.latitude
                existing_location.longitude = listing.location.longitude or existing_location.longitude
            else:
                # Create new location
                db_location = DBLocation(
                    listing_id=db_listing.id,
                    city=listing.location.city,
                    department=listing.location.department,
                    region=listing.location.region,
                    country=listing.location.country,
                    full_address=listing.location.full_address,
                    latitude=listing.location.latitude,
                    longitude=listing.location.longitude
                )
                session.add(db_location)
    
    def _save_listing_images(self, session, listing: Listing, db_listing: DBListing) -> None:
        """Save or replace image URLs for a listing.
        
        Parameters
        ----------
        session : Session
            SQLAlchemy session.
        listing : Listing
            The original listing object.
        db_listing : DBListing
            The database listing object.
        """
        if listing.images:
            # Delete existing images for this listing
            session.query(Image).filter(Image.listing_id == db_listing.id).delete()
            session.flush()
            
            # Add new images
            for index, image_url in enumerate(listing.images):
                db_image = Image(
                    listing_id=db_listing.id,
                    url=image_url,
                    order_index=index
                )
                session.add(db_image)
    
    def _save_listing_amenities(self, session, listing: Listing, db_listing: DBListing) -> None:
        """Save or replace amenities for a listing.
        
        Parameters
        ----------
        session : Session
            SQLAlchemy session.
        listing : Listing
            The original listing object.
        db_listing : DBListing
            The database listing object.
        """
        if listing.amenities:
            # Clear existing amenities for this listing
            db_listing.amenities.clear()
            session.flush()
            
            # Add new amenities
            for amenity_name in listing.amenities:
                # Get or create amenity
                amenity = self._get_or_create_amenity(session, amenity_name)
                # Associate with listing
                db_listing.amenities.append(amenity)
    
    def _update_existing_listing(self, session, listing: Listing, db_listing: DBListing) -> None:
        """Update an existing listing with new data.
        
        Parameters
        ----------
        session : Session
            SQLAlchemy session.
        listing : Listing
            The source listing object with new data.
        db_listing : DBListing
            The existing database listing to update.
        """
        # Update basic fields
        if listing.title:
            db_listing.title = listing.title
        if listing.url:
            db_listing.url = listing.url
        if listing.rating is not None:
            db_listing.rating = listing.rating
        if listing.reviewsCount is not None:
            db_listing.reviews_count = listing.reviewsCount
        if listing.guests is not None:
            db_listing.guests = listing.guests
        if listing.bedrooms is not None:
            db_listing.bedrooms = listing.bedrooms
        if listing.beds is not None:
            db_listing.beds = listing.beds
        if listing.bathrooms is not None:
            db_listing.bathrooms = listing.bathrooms
        if listing.guestFavorite is not None:
            db_listing.guest_favorite = listing.guestFavorite
        if listing.superhost is not None:
            db_listing.superhost = listing.superhost
        
        # Update price if provided
        if listing.price and listing.price.get("amount"):
            try:
                amount_str = listing.price["amount"].replace(" ", "").replace(",", ".")
                new_price_amount = float(amount_str)
                self._update_price_with_tracking(db_listing, new_price_amount)
                db_listing.price_currency = listing.price.get("currency", "EUR")
                db_listing.price_per = listing.price.get("per", "total")
            except ValueError:
                pass
        
        # Update related data
        self._save_listing_location(session, listing, db_listing)
        self._save_listing_images(session, listing, db_listing)
        self._save_listing_amenities(session, listing, db_listing)
    
    def save_initial_results(self, search_url: str, listings: List[Listing]) -> None:
        """Save initial scraping results to database.
        
        Parameters
        ----------
        search_url : str
            The search URL that was scraped.
        listings : List[Listing]
            List of scraped listings.
        """
        with session_scope() as session:
            # Create scraping session
            session_id = self.create_scraping_session(search_url)
            
            # Update session with count
            scraping_session = session.query(ScrapingSession).get(session_id)
            scraping_session.count = len(listings)
            
            # Save each listing
            for listing in listings:
                if not listing.id:  # Skip listings without ID
                    continue
                
                # Check if listing already exists globally (not just in this session)
                existing_listing = session.query(DBListing).filter(
                    DBListing.id == listing.id
                ).first()
                
                if existing_listing:
                    # Update existing listing data but don't change session_id
                    self._update_existing_listing(session, listing, existing_listing)
                else:
                    # Create new listing
                    db_listing = self._convert_listing_to_db(listing, session_id)
                    session.add(db_listing)
                    session.flush()  # Ensure listing is saved before relationships
                    
                    # Save related data
                    self._save_listing_location(session, listing, db_listing)
                    self._save_listing_images(session, listing, db_listing)
                    self._save_listing_amenities(session, listing, db_listing)
        
        print(f"Saved {len(listings)} listings to database: {self.database_path}")
    
    def update_and_save_progress(self, listings: List[Listing]) -> None:
        """Update database with current listings and save progress.
        
        Parameters
        ----------
        listings : List[Listing]
            Updated list of listings.
        """
        if self._current_session_id is None:
            raise ValueError("No current scraping session. Call save_initial_results first.")
        
        with session_scope() as session:
            # Update session timestamp
            scraping_session = session.query(ScrapingSession).get(self._current_session_id)
            if scraping_session:
                scraping_session.last_updated = datetime.datetime.now()
                scraping_session.count = len(listings)
            
            # Update each listing (merge strategy)
            for listing in listings:
                if not listing.id:
                    continue
                
                # Check if listing already exists (in any session)
                existing = session.query(DBListing).filter(
                    DBListing.id == listing.id
                ).first()
                
                if existing:
                    # Update existing listing with proper None checking
                    if listing.title:
                        existing.title = listing.title
                    if listing.url:
                        existing.url = listing.url
                    if listing.rating is not None:
                        existing.rating = listing.rating
                    if listing.reviewsCount is not None:
                        existing.reviews_count = listing.reviewsCount
                    if listing.guests is not None:
                        existing.guests = listing.guests
                    if listing.bedrooms is not None:
                        existing.bedrooms = listing.bedrooms
                    if listing.beds is not None:
                        existing.beds = listing.beds
                    if listing.bathrooms is not None:
                        existing.bathrooms = listing.bathrooms
                    if listing.guestFavorite is not None:
                        existing.guest_favorite = listing.guestFavorite
                    if listing.superhost is not None:
                        existing.superhost = listing.superhost
                    
                    # Update price if provided
                    if listing.price and listing.price.get("amount"):
                        try:
                            amount_str = listing.price["amount"].replace(" ", "").replace(",", ".")
                            new_price_amount = float(amount_str)
                            self._update_price_with_tracking(existing, new_price_amount)
                            existing.price_currency = listing.price.get("currency", "EUR")
                            existing.price_per = listing.price.get("per", "total")
                        except ValueError:
                            pass
                    
                    # Update location if provided
                    if listing.location:
                        existing_location = session.query(DBLocation).filter(
                            DBLocation.listing_id == listing.id
                        ).first()
                        
                        if existing_location:
                            existing_location.city = listing.location.city or existing_location.city
                            existing_location.department = listing.location.department or existing_location.department
                            existing_location.region = listing.location.region or existing_location.region
                            existing_location.country = listing.location.country or existing_location.country
                            existing_location.full_address = listing.location.full_address or existing_location.full_address
                            existing_location.latitude = listing.location.latitude or existing_location.latitude
                            existing_location.longitude = listing.location.longitude or existing_location.longitude
                        else:
                            # Create new location
                            self._save_listing_location(session, listing, existing)
                    
                    # Update images (replace all)
                    if listing.images:
                        # Delete existing images
                        session.query(Image).filter(Image.listing_id == listing.id).delete()
                        session.flush()
                        # Add new images
                        self._save_listing_images(session, listing, existing)
                    
                    # Update amenities (replace all)
                    if listing.amenities:
                        # Clear existing amenities
                        existing.amenities.clear()
                        session.flush()
                        # Add new amenities
                        self._save_listing_amenities(session, listing, existing)
    
    def save_error_data(self, search_url: str, error: Exception, existing_count: int = 0) -> None:
        """Save error information to database.
        
        Parameters
        ----------
        search_url : str
            The search URL that was being scraped.
        error : Exception
            The error that occurred.
        existing_count : int
            Number of listings that were successfully scraped before the error.
        """
        try:
            with session_scope() as session:
                if self._current_session_id:
                    # Update existing session with error info
                    scraping_session = session.query(ScrapingSession).get(self._current_session_id)
                    if scraping_session:
                        scraping_session.error = str(error)
                        scraping_session.interrupted_at = datetime.datetime.now()
                        print(f"Updated session {self._current_session_id} with error information")
                else:
                    # Create new session with error
                    scraping_session = ScrapingSession(
                        search_url=search_url,
                        scraped_at=datetime.datetime.now(),
                        count=existing_count,
                        error=str(error),
                        interrupted_at=datetime.datetime.now()
                    )
                    session.add(scraping_session)
                    print(f"Created error session in database: {self.database_path}")
                    
        except Exception as save_error:
            print(f"Failed to save error data to database: {save_error}")
    
    def get_database_info(self) -> dict:
        """Get information about the database.
        
        Returns
        -------
        dict
            Database information.
        """
        return self.db_manager.get_database_info()
    
    def close(self) -> None:
        """Close the database connection."""
        if self.db_manager:
            self.db_manager.close()
    
    # Override parent methods that use JSON (not needed for SQLite)
    def create_initial_data(self, search_url: str, listings: List[Listing]) -> Dict:
        """Not used in SQLite implementation."""
        return {}
    
    def save_data(self, data: Optional[Dict] = None) -> None:
        """Not used in SQLite implementation."""
        pass
    
    def load_existing_data(self) -> Optional[Dict]:
        """Not used in SQLite implementation."""
        return None
    
    def get_listings_for_update(self, filter_type: str, filter_value: str = None) -> List[DBListing]:
        """Get listings from database that match the specified filter criteria.
        
        Parameters
        ----------
        filter_type : str
            Type of filter to apply ('all', 'missing-location', 'missing-details', 
            'city', 'department', 'region', 'country', 'ids')
        filter_value : str, optional
            Value for the filter (required for city, department, region, country, ids)
            
        Returns
        -------
        List[DBListing]
            List of database listing objects matching the criteria
        """
        with session_scope() as session:
            query = session.query(DBListing)
            
            if filter_type == "all":
                # Get all listings
                listings = query.all()
            
            elif filter_type == "missing-location":
                # Get listings without location information
                listings = query.outerjoin(DBLocation).filter(
                    DBLocation.listing_id.is_(None)
                ).all()
            
            elif filter_type == "missing-details":
                # Get listings without detail information (guests, bedrooms, beds, bathrooms)
                listings = query.filter(
                    or_(
                        DBListing.guests.is_(None),
                        DBListing.bedrooms.is_(None),
                        DBListing.beds.is_(None),
                        DBListing.bathrooms.is_(None)
                    )
                ).all()
            
            elif filter_type == "city":
                if not filter_value:
                    raise ValueError("city filter requires a value")
                # Get listings from specific city
                listings = query.join(DBLocation).filter(
                    DBLocation.city == filter_value
                ).all()
            
            elif filter_type == "department":
                if not filter_value:
                    raise ValueError("department filter requires a value")
                # Get listings from specific department
                listings = query.join(DBLocation).filter(
                    DBLocation.department == filter_value
                ).all()
            
            elif filter_type == "region":
                if not filter_value:
                    raise ValueError("region filter requires a value")
                # Get listings from specific region
                listings = query.join(DBLocation).filter(
                    DBLocation.region == filter_value
                ).all()
            
            elif filter_type == "country":
                if not filter_value:
                    raise ValueError("country filter requires a value")
                # Get listings from specific country
                listings = query.join(DBLocation).filter(
                    DBLocation.country == filter_value
                ).all()
            
            elif filter_type == "ids":
                if not filter_value:
                    raise ValueError("ids filter requires a value")
                # Get listings with specific IDs
                id_list = [id.strip() for id in filter_value.split(',')]
                listings = query.filter(
                    DBListing.id.in_(id_list)
                ).all()
            
            else:
                raise ValueError(f"Unknown filter type: {filter_type}")
            
            # Detach objects from session to avoid lazy loading issues
            for listing in listings:
                session.expunge(listing)
            
            print(f"Found {len(listings)} listings matching filter '{filter_type}' with value '{filter_value}'")
            return listings
    
    def update_single_listing(self, listing: Listing) -> None:
        """Update a single existing listing in the database without requiring a session.
        
        Parameters
        ----------
        listing : Listing
            The listing object with updated data.
        """
        with session_scope() as session:
            # Find the existing listing
            existing = session.query(DBListing).filter(
                DBListing.id == listing.id
            ).first()
            
            if existing:
                # Update the existing listing using the same logic as update_and_save_progress
                if listing.title:
                    existing.title = listing.title
                if listing.url:
                    existing.url = listing.url
                if listing.rating is not None:
                    existing.rating = listing.rating
                if listing.reviewsCount is not None:
                    existing.reviews_count = listing.reviewsCount
                if listing.guests is not None:
                    existing.guests = listing.guests
                if listing.bedrooms is not None:
                    existing.bedrooms = listing.bedrooms
                if listing.beds is not None:
                    existing.beds = listing.beds
                if listing.bathrooms is not None:
                    existing.bathrooms = listing.bathrooms
                if listing.guestFavorite is not None:
                    existing.guest_favorite = listing.guestFavorite
                if listing.superhost is not None:
                    existing.superhost = listing.superhost
                
                # Update price if provided
                if listing.price and listing.price.get("amount"):
                    try:
                        amount_str = listing.price["amount"].replace(" ", "").replace(",", ".")
                        new_price_amount = float(amount_str)
                        self._update_price_with_tracking(existing, new_price_amount)
                        existing.price_currency = listing.price.get("currency", "EUR")
                        existing.price_per = listing.price.get("per", "total")
                    except ValueError:
                        pass
                
                # Update location if provided
                if listing.location:
                    existing_location = session.query(DBLocation).filter(
                        DBLocation.listing_id == listing.id
                    ).first()
                    
                    if existing_location:
                        if listing.location.city:
                            existing_location.city = listing.location.city
                        if listing.location.department:
                            existing_location.department = listing.location.department
                        if listing.location.region:
                            existing_location.region = listing.location.region
                        if listing.location.country:
                            existing_location.country = listing.location.country
                        if listing.location.full_address:
                            existing_location.full_address = listing.location.full_address
                        if listing.location.latitude:
                            existing_location.latitude = listing.location.latitude
                        if listing.location.longitude:
                            existing_location.longitude = listing.location.longitude
                    else:
                        # Create new location
                        self._save_listing_location(session, listing, existing)
                
                # Update images (replace all)
                if listing.images:
                    # Delete existing images
                    session.query(Image).filter(Image.listing_id == listing.id).delete()
                    session.flush()
                    # Add new images
                    self._save_listing_images(session, listing, existing)
                
                # Update amenities (replace all)
                if listing.amenities:
                    # Clear existing amenities
                    existing.amenities.clear()
                    session.flush()
                    # Add new amenities
                    self._save_listing_amenities(session, listing, existing)