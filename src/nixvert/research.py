"""Offline research links. These links provide no verified ad/contact evidence."""

import re
from urllib.parse import urlencode, urlsplit, urlunsplit


def research_links(advertiser: str, website: str | None = None, country: str = "US") -> dict:
    advertiser = advertiser.strip()
    if not advertiser or len(advertiser) > 160 or any(ord(c) < 32 for c in advertiser):
        raise ValueError(
            "advertiser must be a public name of 1–160 characters without control characters"
        )
    country = country.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}|ALL", country):
        raise ValueError("country must be a two-letter country code or ALL")
    links = {}
    if website:
        parsed = urlsplit(website.strip())
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            raise ValueError("website must be an HTTP(S) URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("website must not contain credentials")
        # Research links need the public page, not a query token or fragment.
        links["advertiser_website"] = urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path or "/", "", "")
        )
    links["meta_ad_library"] = "https://www.facebook.com/ads/library/?" + urlencode(
        {"active_status": "active", "ad_type": "all", "country": country, "q": advertiser}
    )
    links["public_web_search"] = "https://www.google.com/search?" + urlencode(
        {"q": f'"{advertiser}" ads'}
    )
    return {
        "advertiser": advertiser,
        "country": country,
        "links": links,
        "network_requests": 0,
        "meta_api_connected": False,
        "verification": "Links only; no page, advertiser identity, active ad or performance has been verified.",
        "next_action": (
            "Review the actual advertiser/page; retain ad/source URLs, observation time and rights notes. "
            "Use add-prospect and record-audit only with the required factual evidence."
        ),
    }
