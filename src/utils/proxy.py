"""Proxy utilities for Camoufox/Playwright."""

import urllib.parse as urlparse
from typing import Optional


def parse_proxy(proxy_url: str) -> Optional[dict]:
    """Parse proxy string into dictionary accepted by Camoufox.

    Accepts proxy strings of the form ``scheme://user:pass@host:port`` or
    ``scheme://host:port``.  Returns a dictionary with keys expected
    by Playwright: ``server``, ``username``, ``password``.

    Parameters
    ----------
    proxy_url : str
        The proxy URL to parse.

    Returns
    -------
    dict or None
        Dictionary with proxy configuration or None if parsing fails.
    """
    try:
        parsed_proxy = urlparse.urlparse(proxy_url)
        server = f"{parsed_proxy.scheme}://{parsed_proxy.hostname}:{parsed_proxy.port}"
        credentials = {}
        if parsed_proxy.username:
            credentials["username"] = parsed_proxy.username
        if parsed_proxy.password:
            credentials["password"] = parsed_proxy.password
        return {"server": server, **credentials}
    except Exception:
        # If parsing fails, return None so Camoufox will ignore proxy
        return None