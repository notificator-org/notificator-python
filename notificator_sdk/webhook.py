"""Проверка подписи вебхуков Notificator."""

from __future__ import annotations

import hashlib
import hmac
from typing import Optional, Union

SIGNATURE_HEADER = "X-Notificator-Signature"
"""Заголовок с подписью: ``sha256=<hex HMAC-SHA256 тела>``."""

EVENT_HEADER = "X-Notificator-Event"
"""Заголовок с событием: incomingMessage · messageStatus · stateChanged · test."""


def verify_webhook(raw_body: Union[bytes, str], signature_header: Optional[str], secret: str) -> bool:
    """Подпись вебхука верна.

    raw_body — тело запроса как пришло (до json.loads); signature_header — значение X-Notificator-Signature;
    secret — webhookSecret из кабинета. Сравнение за постоянное время. Пустая или неверная подпись — False.
    """
    if not secret or not isinstance(signature_header, str):
        return False
    header = signature_header.strip()
    if not header.lower().startswith("sha256="):
        return False
    body = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
    want = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[len("sha256="):].lower().encode("ascii", "replace"), want.encode("ascii"))
