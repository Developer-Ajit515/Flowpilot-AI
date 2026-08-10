"""Email delivery abstraction.

FlowPilot never sends email silently: drafts are approved by a human
first (AI Action Center), then handed to this provider.

- OutboxEmailProvider (default): records the message in the audit trail
  / returns a structured result without external delivery. This is the
  honest development default — it does not pretend an email was
  delivered to a real mailbox.
- A production deployment plugs in a real provider (Resend, SES,
  Postmark, ...) by implementing EmailProvider and setting
  EMAIL_PROVIDER_API_KEY plus the provider class in configuration.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.core.logging import get_logger

logger = get_logger("email")


class EmailProvider(ABC):
    @abstractmethod
    def send(self, *, to_label: str, subject: str, body: str) -> dict:
        ...


class OutboxEmailProvider(EmailProvider):
    """Stores the approved email as an 'outbox' record result."""

    def send(self, *, to_label: str, subject: str, body: str) -> dict:
        logger.info("email.outbox", to=to_label, subject=subject, length=len(body))
        return {
            "delivery": "outbox",
            "note": (
                "Email stored in outbox. Configure a real email provider "
                "(EMAIL_PROVIDER_API_KEY) to enable external delivery."
            ),
            "to": to_label,
            "subject": subject,
        }


_provider: EmailProvider | None = None


def get_email_provider() -> EmailProvider:
    global _provider
    if _provider is None:
        _provider = OutboxEmailProvider()
    return _provider


def set_email_provider(provider: EmailProvider | None) -> None:
    global _provider
    _provider = provider
