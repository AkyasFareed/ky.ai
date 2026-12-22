"""Optional, non-authoritative Telegram reviewer notification helper.

Design invariants:
- Disabled by default unless BOTH `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
  are explicitly configured in runtime settings.
- Strictly fire-and-forget operational notification: NEVER a source of truth
  for review status and NEVER raises to block or roll back a review decision.
- Never logs or leaks `TELEGRAM_BOT_TOKEN`.
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

HttpPostFn = Callable[..., Any]


class TelegramReviewerNotifier:
    """Sends optional best-effort Telegram alerts on staging review decisions."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        http_post: HttpPostFn | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_post: HttpPostFn = http_post or httpx.post

    def _extract_token(self) -> str:
        raw = self._settings.TELEGRAM_BOT_TOKEN
        if raw is None:
            return ""
        if hasattr(raw, "get_secret_value"):
            return str(raw.get_secret_value()).strip()
        return str(raw).strip()

    @property
    def is_enabled(self) -> bool:
        token = self._extract_token()
        chat_id = (self._settings.TELEGRAM_CHAT_ID or "").strip()
        return bool(token and chat_id)

    def notify_staging_decision(
        self,
        *,
        record_id: uuid.UUID,
        decision: str,
        actor_id: str | None,
        notes: str | None = None,
        source_type: str | None = None,
    ) -> bool:
        """Send a non-blocking Telegram notification if configured.

        Returns True if Telegram accepted the message, False if disabled or on error.
        """
        if not self.is_enabled:
            return False

        token = self._extract_token()
        chat_id = (self._settings.TELEGRAM_CHAT_ID or "").strip()
        url = f"https://api.telegram.org/bot{token}/sendMessage"

        lines = [
            f"[Ky.ai Reviewer] Staging decision: {decision}",
            f"Record: {record_id}",
            f"Actor: {actor_id or 'admin'}",
        ]
        if source_type:
            lines.append(f"Source type: {source_type}")
        if notes:
            lines.append(f"Notes: {notes[:300]}")

        try:
            response = self._http_post(
                url,
                json={"chat_id": chat_id, "text": "\n".join(lines)},
                timeout=self._settings.TELEGRAM_TIMEOUT_SEC,
            )
            status_code = getattr(response, "status_code", 200)
            if status_code >= 400:
                logger.warning(
                    "Telegram reviewer notification returned HTTP %s for record %s.",
                    status_code,
                    record_id,
                )
                return False
            return True
        except (httpx.HTTPError, OSError, ValueError, RuntimeError) as exc:
            # Never log URL/token; only exception type and record_id.
            logger.warning(
                "Telegram reviewer notification failed (%s) for record %s; review state unaffected.",
                type(exc).__name__,
                record_id,
            )
            return False
