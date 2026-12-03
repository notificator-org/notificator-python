"""Клиент публичного API Notificator. Только стандартная библиотека (urllib)."""

from __future__ import annotations

import json
import math
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, Optional, Union, cast

from .errors import NotificatorError
from .types import (
    CheckWhatsappResponse,
    LogoutResponse,
    QrResponse,
    SendMessageResponse,
    StateResponse,
)

DEFAULT_API_URL = "https://server.notificator.org"
DEFAULT_TIMEOUT = 30.0  # секунды
MAX_MESSAGE_LEN = 20000
MAX_WAIT_SECONDS = 60  # дольше при wait_on_test_rate_limit не ждём (интервал тестового режима — 15 с)

_PHONE_CHARS = re.compile(r"^[0-9+\s()\-]+$")


def to_digits(phone: Union[str, int]) -> str:
    """Номер в формате сервера — только цифры (8–15).

    Принимает «+996 555 123-456», «(996) 555-123-456», «996555123456», число или chatId «996555123456@c.us».
    Иначе — NotificatorError с кодом invalid_phone (до запроса).
    """
    if isinstance(phone, bool):
        raise NotificatorError(0, "invalid_phone", "phone number must be 8–15 digits")
    s = str(phone).strip() if isinstance(phone, (str, int)) else ""
    if s.endswith("@c.us"):
        s = s[: -len("@c.us")]
    if not _PHONE_CHARS.match(s):
        raise NotificatorError(0, "invalid_phone", "phone number must be 8–15 digits")
    digits = re.sub(r"\D", "", s)
    if not 8 <= len(digits) <= 15:
        raise NotificatorError(0, "invalid_phone", "phone number must be 8–15 digits")
    return digits


def to_chat_id(to: Union[str, int]) -> str:
    """chatId личного чата: «996555123456@c.us». Другой готовый адрес с «@» передаётся серверу как есть."""
    if isinstance(to, str):
        to = to.strip()
        if "@" in to and not to.endswith("@c.us"):
            return to
    return to_digits(to) + "@c.us"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:  # редиректы не выполняем
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class Notificator:
    """Клиент публичного API одного подключения.

    Токен не попадает в текст ошибок и в repr/str клиента.
    """

    __slots__ = ("api_url", "id_instance", "timeout", "wait_on_test_rate_limit", "_api_token", "_sleep")

    def __init__(
        self,
        id_instance: Union[int, str],
        api_token: str,
        api_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        wait_on_test_rate_limit: bool = False,
    ) -> None:
        """wait_on_test_rate_limit — тестовый режим: при test_rate_limit подождать retry_after секунд и повторить
        запрос один раз (по умолчанию выключено). test_daily_limit и test_recipients_limit не повторяются никогда."""
        id_str = str(id_instance).strip()
        if not id_str.isdigit():
            raise NotificatorError(0, "invalid_config", "id_instance must be a number")
        token = (api_token or "").strip()
        if not token or re.search(r"[/?#\s]", token):
            raise NotificatorError(0, "invalid_config", "api_token is empty or malformed")
        self.api_url = (api_url or "").strip().rstrip("/") or DEFAULT_API_URL
        self.id_instance = id_str
        self.timeout = timeout if timeout and timeout > 0 else DEFAULT_TIMEOUT
        self.wait_on_test_rate_limit = bool(wait_on_test_rate_limit)
        self._sleep: Callable[[float], None] = time.sleep  # подменяется в тестах
        self._api_token = token

    def __repr__(self) -> str:
        return f"Notificator(api_url={self.api_url!r}, id_instance={self.id_instance!r}, api_token='***')"

    __str__ = __repr__

    def get_state(self) -> StateResponse:
        """Состояние номера: notAuthorized · starting · authorized. Работает без оплаты."""
        return cast(StateResponse, self._request("GET", "getStateInstance"))

    def get_qr(self) -> QrResponse:
        """QR для привязки номера (base64 PNG в message). Код обновляется примерно каждые 20 с. Без оплаты."""
        return cast(QrResponse, self._request("GET", "qr"))

    def logout(self) -> LogoutResponse:
        """Отвязать номер от подключения. Работает без оплаты."""
        return cast(LogoutResponse, self._request("GET", "logout"))

    def check_whatsapp(self, phone: Union[str, int]) -> CheckWhatsappResponse:
        """Есть ли номер в WhatsApp. Номер — в любом виде или chatId «…@c.us». Нужна оплата."""
        return cast(CheckWhatsappResponse, self._request("POST", "checkWhatsapp", {"phoneNumber": int(to_digits(phone))}))

    def send_message(self, to: Union[str, int], text: str) -> SendMessageResponse:
        """Отправить текст. Получатель — номер в любом виде или chatId «…@c.us». Текст — 1–20 000 символов. Нужна оплата."""
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_LEN:
            raise NotificatorError(0, "invalid_request", "text must be 1–20000 characters")
        return cast(SendMessageResponse, self._request("POST", "sendMessage", {"chatId": to_chat_id(to), "message": text}))

    def _request(self, method: str, name: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            return self._once(method, name, body)
        except NotificatorError as err:
            # Только test_rate_limit и только если вызывающий попросил: один повтор после паузы.
            if (
                self.wait_on_test_rate_limit
                and err.code == "test_rate_limit"
                and (err.retry_after or 0) <= MAX_WAIT_SECONDS
            ):
                self._sleep(max(err.retry_after or 1, 1))
                return self._once(method, name, body)
            raise

    def _once(self, method: str, name: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = "%s/waInstance%s/%s/%s" % (
            self.api_url,
            self.id_instance,
            name,
            urllib.parse.quote(self._api_token, safe=""),
        )
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with _opener.open(req, timeout=self.timeout) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read() if e.fp is not None else b""
            e.close()
            payload = _parse(raw)
            obj = payload if isinstance(payload, dict) else {}
            code = obj.get("code")
            msg = obj.get("error") or obj.get("message")
            recipients = obj.get("recipients")
            raise NotificatorError(
                status,
                code if isinstance(code, str) else "http_error",
                self._redact(msg if isinstance(msg, str) else "HTTP %d" % status),
                retry_after=parse_retry_after(obj.get("retryAfter"), e.headers.get("Retry-After") if e.headers else None),
                recipients=[r for r in recipients if isinstance(r, str)] if isinstance(recipients, list) else None,
            ) from None
        except (socket.timeout, TimeoutError):
            raise NotificatorError(0, "timeout", "%s: no response within %g s" % (name, self.timeout)) from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise NotificatorError(0, "timeout", "%s: no response within %g s" % (name, self.timeout)) from None
            # Текст сетевой ошибки может содержать адрес запроса — с токеном.
            raise NotificatorError(0, "network_error", "%s: %s" % (name, self._redact(str(e.reason)))) from None
        except OSError as e:
            raise NotificatorError(0, "network_error", "%s: %s" % (name, self._redact(str(e)))) from None
        payload = _parse(raw)
        if not isinstance(payload, dict):
            raise NotificatorError(status, "invalid_response", "%s: response is not a JSON object" % name)
        return payload

    def _redact(self, s: str) -> str:
        return s.replace(self._api_token, "***").replace(urllib.parse.quote(self._api_token, safe=""), "***")


def parse_retry_after(from_body: Any, header: Optional[str], now: Optional[float] = None) -> Optional[int]:
    """Секунды до повтора: поле retryAfter тела, иначе заголовок Retry-After (секунды или HTTP-дата). Нет — None."""
    if isinstance(from_body, (int, float)) and not isinstance(from_body, bool) and from_body >= 0:
        return int(math.ceil(from_body))
    h = (header or "").strip()
    if not h:
        return None
    if h.isdigit():
        return int(h)
    try:
        at = parsedate_to_datetime(h).timestamp()
    except (TypeError, ValueError, IndexError):
        return None
    return max(int(math.ceil(at - (time.time() if now is None else now))), 0)


def _parse(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        return None
