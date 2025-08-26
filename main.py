#!/usr/bin/env python3
"""
Airbnb Scraper Main Entry Point
===============================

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
    python main.py \\
        --url "https://www.airbnb.fr/s/France/homes?..." \\
        -o results.json

The resulting JSON will include a ``scraped_at`` timestamp, the canonical
``search_url``, the total number of listings, and an array of listing objects.
Each listing object contains at least an ``id``, ``title``, ``url``, ``price``
(amount and currency) and, when available, ``rating`` and ``reviewsCount``.

Note: this script relies solely on the DOM to extract listing information.
Airbnb frequently changes its front‑end, so selectors may need adjustment.
"""

import argparse
import sys
from typing import List, Optional

from src.core.scraper import run_scraper, update_existing_listings_details
from src.utils.data_manager import DataManager
from src.utils.sqlite_data_manager import SQLiteDataManager
from src.utils.url_normalizer import normalize_airbnb_url


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point for the Airbnb scraper."""
    parser = argparse.ArgumentParser(description="Scrape Airbnb listings using Camoufox and Playwright.")
    parser.add_argument("--url", help="Full Airbnb search URL to scrape (required for normal scraping mode)")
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
    parser.add_argument(
        "--database",
        action="store_true",
        help="Save results to SQLite database instead of JSON file. Creates 'airbnb_data.db' in current directory.",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default="airbnb_data.db",
        help="Path to SQLite database file when --database is used (default: airbnb_data.db)",
    )
    
    # Update details only mode - for updating existing listings without scraping search pages
    parser.add_argument(
        "--update-details-only",
        action="store_true",
        help="Update details of existing listings in database without scraping search pages. Must be used with exactly one filter option below.",
    )
    
    # Filter options for --update-details-only mode
    parser.add_argument(
        "--all",
        action="store_true",
        help="Update all existing listings (use with --update-details-only)",
    )
    parser.add_argument(
        "--missing-location",
        action="store_true",
        help="Update only listings without location information (use with --update-details-only)",
    )
    parser.add_argument(
        "--missing-details",
        action="store_true",
        help="Update only listings without detail information like guests, bedrooms, beds, bathrooms (use with --update-details-only)",
    )
    parser.add_argument(
        "--city",
        type=str,
        help="Update only listings from a specific city (use with --update-details-only)",
    )
    parser.add_argument(
        "--department",
        type=str,
        help="Update only listings from a specific department (use with --update-details-only)",
    )
    parser.add_argument(
        "--region",
        type=str,
        help="Update only listings from a specific region (use with --update-details-only)",
    )
    parser.add_argument(
        "--country",
        type=str,
        help="Update only listings from a specific country (use with --update-details-only)",
    )
    parser.add_argument(
        "--ids",
        type=str,
        help="Update only listings with specific IDs (comma-separated, use with --update-details-only)",
    )
    
    args = parser.parse_args(argv)
    
    # Validation for --update-details-only mode
    if args.update_details_only:
        # URL is not required for update-details-only mode
        pass
    else:
        # URL is required for normal scraping mode
        if not args.url:
            parser.error("--url is required for normal scraping mode")
    
    if args.update_details_only:
        # Check that database mode is enabled
        if not args.database:
            parser.error("--update-details-only requires --database to be used")
        
        # Check that exactly one filter is specified
        filter_options = [
            args.all, 
            args.missing_location, 
            args.missing_details, 
            args.city, 
            args.department, 
            args.region, 
            args.country, 
            args.ids
        ]
        active_filters = [f for f in filter_options if f]
        
        if len(active_filters) == 0:
            parser.error("--update-details-only requires exactly one filter option (--all, --missing-location, --missing-details, --city, --department, --region, --country, or --ids)")
        elif len(active_filters) > 1:
            parser.error("--update-details-only can only be used with one filter option at a time")
    else:
        # Check that filter options are not used without --update-details-only
        filter_options = [
            args.all, 
            args.missing_location, 
            args.missing_details, 
            args.city, 
            args.department, 
            args.region, 
            args.country, 
            args.ids
        ]
        if any(filter_options):
            parser.error("Filter options (--all, --missing-location, etc.) can only be used with --update-details-only")
    
    # Choose data manager based on options
    if args.database:
        data_manager = SQLiteDataManager(args.db_path)
        print(f"Using SQLite database: {args.db_path}")
    else:
        data_manager = DataManager(args.output)
        print(f"Using JSON output: {args.output}")
    
    try:
        if args.update_details_only:
            # Determine filter type and value
            filter_type = None
            filter_value = None
            
            if args.all:
                filter_type = "all"
            elif args.missing_location:
                filter_type = "missing-location"
            elif args.missing_details:
                filter_type = "missing-details"
            elif args.city:
                filter_type = "city"
                filter_value = args.city
            elif args.department:
                filter_type = "department"
                filter_value = args.department
            elif args.region:
                filter_type = "region"
                filter_value = args.region
            elif args.country:
                filter_type = "country"
                filter_value = args.country
            elif args.ids:
                filter_type = "ids"
                filter_value = args.ids
            
            # Update existing listings details
            update_existing_listings_details(
                filter_type=filter_type,
                filter_value=filter_value,
                headless=args.headless,
                geoip=args.geoip,
                proxy=args.proxy,
                data_manager=data_manager,
            )
        else:
            # Normal scraping mode
            # Normalize the URL before scraping
            normalized_url = normalize_airbnb_url(args.url)
            print(f"Normalized search URL: {normalized_url}")
            
            run_scraper(
                normalized_url,
                args.output,
                args.headless,
                args.max_pages,
                geoip=args.geoip,
                proxy=args.proxy,
                fetch_details=args.details,
                data_manager=data_manager,
            )
    except Exception as exc:
        # Use the chosen data manager to handle error data saving
        if not args.update_details_only:
            data_manager.save_error_data(args.url, exc)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())