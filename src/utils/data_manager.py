"""Data management utilities for saving and loading scraper results."""

import datetime
import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional

from ..models.listing import Listing


class DataManager:
    """Handles saving, loading, and updating of scraper data."""
    
    def __init__(self, output_path: str):
        """Initialize DataManager with output file path.
        
        Parameters
        ----------
        output_path : str
            Path to the output JSON file.
        """
        self.output_path = Path(output_path)
        self._data: Optional[Dict] = None
    
    def create_initial_data(self, search_url: str, listings: List[Listing]) -> Dict:
        """Create initial data structure for scraper results.
        
        Parameters
        ----------
        search_url : str
            The search URL that was scraped.
        listings : List[Listing]
            List of scraped listings.
            
        Returns
        -------
        Dict
            Initial data structure.
        """
        self._data = {
            "scraped_at": datetime.datetime.now().isoformat(),
            "search_url": search_url,
            "count": len(listings),
            "listings": [asdict(lst) for lst in listings],
        }
        return self._data
    
    def save_data(self, data: Optional[Dict] = None) -> None:
        """Save data to the output file.
        
        Parameters
        ----------
        data : Dict, optional
            Data to save. If None, uses internal data.
        """
        if data is None:
            data = self._data
        
        if data is None:
            raise ValueError("No data to save. Call create_initial_data first.")
        
        with open(self.output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def save_initial_results(self, search_url: str, listings: List[Listing]) -> None:
        """Save initial scraping results.
        
        Parameters
        ----------
        search_url : str
            The search URL that was scraped.
        listings : List[Listing]
            List of scraped listings.
        """
        data = self.create_initial_data(search_url, listings)
        self.save_data(data)
        print(f"Saved {len(listings)} listings to {self.output_path}")
    
    def update_and_save_progress(self, listings: List[Listing]) -> None:
        """Update data with current listings and save progress.
        
        Parameters
        ----------
        listings : List[Listing]
            Updated list of listings.
        """
        if self._data is None:
            raise ValueError("No initial data. Call create_initial_data first.")
        
        # Update the data
        self._data["listings"] = [asdict(lst) for lst in listings]
        self._data["last_updated"] = datetime.datetime.now().isoformat()
        self._data["count"] = len(listings)
        
        # Save to file
        self.save_data()
    
    def load_existing_data(self) -> Optional[Dict]:
        """Load existing data from file if it exists.
        
        Returns
        -------
        Dict or None
            Existing data if file exists, None otherwise.
        """
        if not self.output_path.exists():
            return None
        
        try:
            with open(self.output_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None
    
    def save_error_data(self, search_url: str, error: Exception, existing_count: int = 0) -> None:
        """Save error information while preserving any existing data.
        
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
            # Try to load existing data first
            existing_data = self.load_existing_data()
            if existing_data:
                # Add error information to existing data
                existing_data["error"] = str(error)
                existing_data["interrupted_at"] = datetime.datetime.now().isoformat()
                self.save_data(existing_data)
                print(f"Script interrupted. Preserved {existing_data.get('count', 0)} listings in {self.output_path}")
            else:
                # Create minimal error file
                error_data = {
                    "scraped_at": datetime.datetime.now().isoformat(),
                    "search_url": search_url,
                    "count": existing_count,
                    "listings": [],
                    "error": str(error),
                    "interrupted_at": datetime.datetime.now().isoformat()
                }
                self.save_data(error_data)
                print(f"Script interrupted. Created error file at {self.output_path}")
        except Exception as save_error:
            print(f"Failed to save error data: {save_error}")
    
    @property
    def data(self) -> Optional[Dict]:
        """Get the current data.
        
        Returns
        -------
        Dict or None
            Current data or None if not initialized.
        """
        return self._data