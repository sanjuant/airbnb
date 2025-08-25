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

from src.core.scraper import run_scraper
from src.utils.data_manager import DataManager
from src.utils.sqlite_data_manager import SQLiteDataManager


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point for the Airbnb scraper."""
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
    args = parser.parse_args(argv)
    
    # Choose data manager based on options
    if args.database:
        data_manager = SQLiteDataManager(args.db_path)
        print(f"Using SQLite database: {args.db_path}")
    else:
        data_manager = DataManager(args.output)
        print(f"Using JSON output: {args.output}")
    
    try:
        run_scraper(
            args.url,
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
        data_manager.save_error_data(args.url, exc)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())