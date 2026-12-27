"""Locate the shared PISS-KTB core (``app.integrations.piss_ktb``).

Single source of truth: the parser/client live in the backend package at
``backend/app/integrations/piss_ktb`` and depend only on httpx +
pydantic-settings, so they can be imported here without the FastAPI backend.
Resolution order:
1. already importable (backend installed / on PYTHONPATH);
2. ``PISS_KTB_CORE_PATH`` env var pointing at a directory containing ``app/``;
3. the monorepo layout (``<repo>/backend``).
"""

import importlib
import os
import sys
from pathlib import Path
from types import ModuleType

_MODULE = "app.integrations.piss_ktb"


def _has_core(root: Path) -> bool:
    return (root / "app" / "integrations" / "piss_ktb" / "__init__.py").is_file()


def load_core() -> ModuleType:
    try:
        return importlib.import_module(_MODULE)
    except ImportError:
        pass
    candidates = [
        os.environ.get("PISS_KTB_CORE_PATH"),
        str(Path(__file__).resolve().parents[3] / "backend"),
    ]
    for candidate in candidates:
        if candidate and _has_core(Path(candidate)):
            sys.path.insert(0, str(Path(candidate)))
            return importlib.import_module(_MODULE)
    raise ImportError(
        "Cannot find the PISS-KTB core (app.integrations.piss_ktb). Run from the Ky.ai "
        "monorepo or set PISS_KTB_CORE_PATH to the directory that contains 'app/'."
    )


core = load_core()
