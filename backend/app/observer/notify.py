"""Incident notifications: Telegram when configured, otherwise a dry run (log only).

Telegram is used only when BOTH TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set. The
message is fixed-template text (rule, severity, summary, trace id), masked; the bot token
travels in the URL path, so the URL is never logged and this client is not traced.
"""

import logging
import time
from typing import Protocol

import httpx

from app.core.config import Settings
from app.observability.metrics import NOTIFICATIONS, record_provider_call, status_class
from app.observability.tracing import mask_text
from app.observer.rules import Finding

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE = 1000


def format_message(finding: Finding, *, resolved: bool = False) -> str:
    state = "RESOLVED" if resolved else finding.severity.upper()
    lines = [f"[DropGenius] {state}: {finding.title}", finding.summary]
    if finding.trace_ids:
        lines.append(f"Trace: {finding.trace_ids[0]}")
    if not resolved:
        lines.append(f"Next step: {finding.recommendation}")
    return mask_text("\n".join(lines))[:MAX_MESSAGE]


class Notifier(Protocol):
    channel: str

    def send(self, text: str) -> bool: ...


class DryRunNotifier:
    """Logs what would be sent. The default: nothing leaves the machine."""

    channel = "dry_run"

    def send(self, text: str) -> bool:
        logger.info("Observer notification (dry run): %s", text.replace("\n", " | "))
        NOTIFICATIONS.labels(self.channel, "logged").inc()
        return True


class TelegramNotifier:
    channel = "telegram"

    def __init__(self, client: httpx.Client, *, token: str, chat_id: str) -> None:
        self._client = client
        self._token = token
        self._chat_id = chat_id

    def send(self, text: str) -> bool:
        started = time.perf_counter()
        try:
            response = self._client.post(
                f"{TELEGRAM_API}/bot{self._token}/sendMessage",
                json={"chat_id": self._chat_id, "text": text, "disable_web_page_preview": True},
            )
        except httpx.HTTPError as exc:
            record_provider_call("telegram", "connection_error", time.perf_counter() - started)
            NOTIFICATIONS.labels(self.channel, "failed").inc()
            logger.warning("Telegram notification failed (%s)", type(exc).__name__)
            return False
        record_provider_call(
            "telegram", status_class(response.status_code), time.perf_counter() - started
        )
        ok = response.status_code == 200
        NOTIFICATIONS.labels(self.channel, "sent" if ok else "failed").inc()
        if not ok:
            logger.warning("Telegram notification refused (HTTP %s)", response.status_code)
        return ok


def make_notifier(settings: Settings, client: httpx.Client | None = None) -> Notifier:
    token = settings.telegram_bot_token.get_secret_value()
    if not (token and settings.telegram_chat_id):
        return DryRunNotifier()
    # Own client: no redirects, short timeout, not OpenTelemetry-instrumented (token in URL).
    http = client or httpx.Client(timeout=10, follow_redirects=False)
    return TelegramNotifier(http, token=token, chat_id=settings.telegram_chat_id)
