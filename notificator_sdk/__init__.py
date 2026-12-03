"""Официальный SDK Notificator для Python: отправка сообщений WhatsApp через API и проверка подписи вебхуков.

Только стандартная библиотека, Python 3.9+.
"""

from .client import DEFAULT_API_URL, DEFAULT_TIMEOUT, Notificator, parse_retry_after, to_chat_id, to_digits
from .errors import TEST_MODE_CODES, NotificatorError
from .types import (
    CheckWhatsappResponse,
    IncomingMessageWebhook,
    InstanceData,
    LogoutResponse,
    MessageData,
    OutgoingMessageStatusWebhook,
    QrResponse,
    SendMessageResponse,
    StateInstance,
    StateInstanceChangedWebhook,
    StateResponse,
    TestWebhook,
    Webhook,
)
from .webhook import EVENT_HEADER, SIGNATURE_HEADER, verify_webhook

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_API_URL",
    "DEFAULT_TIMEOUT",
    "EVENT_HEADER",
    "SIGNATURE_HEADER",
    "TEST_MODE_CODES",
    "CheckWhatsappResponse",
    "IncomingMessageWebhook",
    "InstanceData",
    "LogoutResponse",
    "MessageData",
    "Notificator",
    "NotificatorError",
    "OutgoingMessageStatusWebhook",
    "QrResponse",
    "SendMessageResponse",
    "StateInstance",
    "StateInstanceChangedWebhook",
    "StateResponse",
    "TestWebhook",
    "Webhook",
    "parse_retry_after",
    "to_chat_id",
    "to_digits",
    "verify_webhook",
]
