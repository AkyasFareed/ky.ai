"""PISS-KTB (Pustaka Ilmu Sunni Salafiyah - KTB) Blogger-feed integration.

Shared core used in-process by the backend connector
(``app.acquisition.connectors.piss_ktb``) and by the standalone MCP server
(``mcp_servers/piss_ktb``). This package must stay free of other ``app.*``
imports so the MCP server can load it without the FastAPI backend.

Content is (c) PISS-KTB. Owner policy (until written permission from the PISS-KTB
admins exists): posts are POINTERS ONLY -- used to discover cited kitab (fetched
and verified from Shamela) plus title + link to the original post. Never full-text
public display.
"""

from .client import PissKtbClient
from .config import PissKtbSettings, get_piss_ktb_settings
from .exceptions import (
    PissKtbDisabledError,
    PissKtbError,
    PissKtbNotFoundError,
    PissKtbRateLimitError,
    PissKtbRobotsDisallowedError,
    PissKtbUnavailableError,
)
from .models import FeedPage, KitabRef, PissPost
from .parser import (
    detect_madhhab_hint,
    extract_arabic_segments,
    extract_kitab_refs,
    html_to_text,
    parse_entry,
    redact_personal_data,
)

ATTRIBUTION = {
    "source": "PISS-KTB (Pustaka Ilmu Sunni Salafiyah - KTB)",
    "source_url": "https://www.piss-ktb.com/",
    "copyright": "Copyright (c) PISS-KTB. All rights reserved by the original authors.",
    "usage": (
        "Pointer only: used to discover cited kitab (verified in Shamela) and shown as "
        "title + link to the original post. No full-text display or republication "
        "without written permission from the PISS-KTB admins."
    ),
}

__all__ = [
    "ATTRIBUTION",
    "FeedPage",
    "KitabRef",
    "PissKtbClient",
    "PissKtbDisabledError",
    "PissKtbError",
    "PissKtbNotFoundError",
    "PissKtbRateLimitError",
    "PissKtbRobotsDisallowedError",
    "PissKtbSettings",
    "PissKtbUnavailableError",
    "PissPost",
    "detect_madhhab_hint",
    "extract_arabic_segments",
    "extract_kitab_refs",
    "get_piss_ktb_settings",
    "html_to_text",
    "parse_entry",
    "redact_personal_data",
]
