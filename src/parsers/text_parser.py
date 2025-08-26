"""Text parsing utilities for extracting data from listing cards."""

import re
from typing import Dict, Optional


def parse_listing_element(text: str) -> Dict[str, Optional[str]]:
    """Extract price, rating and review count from the plain text of a listing.

    The search result cards contain all relevant information in their text when
    rendered by the browser.  This helper finds price (the amount before
    ``pour``), rating (the value after the star) and review count (in
    parentheses).

    Parameters
    ----------
    text : str
        The inner text of a listing card.

    Returns
    -------
    dict
        A dictionary with optional ``price``, ``rating`` and ``reviewsCount``.
    """
    result: Dict[str, Optional[str]] = {}
    
    # Extract price before the word "pour" (e.g. "1531 € pour 7 nuits")
    m_price = re.search(r"(\d[\d\s\xa0]*€)[\s\xa0]+pour[\s\xa0]\d+[\s\xa0]nuits", text)
    if m_price:
        amount = m_price.group(1).replace("\xa0", "").replace(" ", "").replace(" ", "")
        # Remove euro symbol for amount and leave it in currency
        amount = amount.replace("€", "")
        result["price"] = amount
    
    # Extract rating and review count (format: "4,97 (34)" or "★ 4,97 (34)")
    # Try with star first
    m_rating = re.search(r"★\s*(\d+[\.,]\d+)", text)
    if m_rating:
        result["rating"] = m_rating.group(1).replace(",", ".")
    else:
        # Try without star (format: "4,97 (34)")
        m_rating = re.search(r"(\d+[\.,]\d+)\s*\(\d+\)", text)
        if m_rating:
            result["rating"] = m_rating.group(1).replace(",", ".")
    
    # Extract review count
    m_reviews = re.search(r"\((\d+)\)", text)
    if m_reviews:
        result["reviewsCount"] = m_reviews.group(1)
        
    return result