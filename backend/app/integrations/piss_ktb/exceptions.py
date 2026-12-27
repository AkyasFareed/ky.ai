"""Errors raised by the PISS-KTB client."""


class PissKtbError(Exception):
    """Base error for the PISS-KTB integration."""


class PissKtbDisabledError(PissKtbError):
    """The integration is disabled by configuration."""


class PissKtbRobotsDisallowedError(PissKtbError):
    """robots.txt (or the feed-only policy) forbids the requested path."""


class PissKtbRateLimitError(PissKtbError):
    """The site kept answering 429/503 after bounded retries."""


class PissKtbUnavailableError(PissKtbError):
    """Network failure, timeout, or a 5xx response after bounded retries."""


class PissKtbNotFoundError(PissKtbError):
    """The requested post does not exist in the feed."""
