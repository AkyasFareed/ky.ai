"""Islamic AI backend application package."""

import time as _time

# Stamped when the package is first imported, before any heavy module loads. Used to keep
# cold-start seconds inside the platform time limit (see GroundedAnswerService.ask).
PROCESS_STARTED_AT = _time.monotonic()
