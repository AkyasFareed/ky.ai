"""Connector registry. Connectors are constructed per run (no global state)."""

import importlib
import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

ConnectorFactory = Callable[[], Any]

_FACTORIES: dict[str, ConnectorFactory] = {}
# Optional connectors owned by other modules; registered lazily when importable.
_OPTIONAL_MODULES: dict[str, tuple[str, str]] = {
    "piss_ktb": ("app.acquisition.connectors.piss_ktb", "PissKtbConnector"),
}


def register_connector(name: str, factory: ConnectorFactory) -> None:
    _FACTORIES[name] = factory


def _default_shamela() -> Any:
    from app.acquisition.connectors.shamela import ShamelaConnector

    return ShamelaConnector()


register_connector("shamela", _default_shamela)


def get_connector(name: str) -> Any | None:
    """Return a fresh connector instance, or None if the connector is not available."""
    factory = _FACTORIES.get(name)
    if factory is None and name in _OPTIONAL_MODULES:
        module_name, cls_name = _OPTIONAL_MODULES[name]
        try:
            module = importlib.import_module(module_name)
            cls = getattr(module, cls_name)
        except (ImportError, AttributeError):
            logger.info("Optional connector '%s' is not available.", name)
            return None
        factory = cls
        _FACTORIES[name] = factory
    return factory() if factory is not None else None


def known_connectors() -> list[str]:
    return sorted(set(_FACTORIES) | set(_OPTIONAL_MODULES))
