"""Единственный тип ошибки SDK."""

from __future__ import annotations

from typing import List, Optional

TEST_MODE_CODES = ("test_recipients_limit", "test_rate_limit", "test_daily_limit")
"""Коды ограничений тестового режима (подключение не оплачено)."""


class NotificatorError(Exception):
    """Ошибка запроса к Notificator.

    status — HTTP-статус ответа (0 — ответа не было: неверный номер, сеть, таймаут);
    code — код ошибки сервера (not_authorized, test_rate_limit, …) или SDK
    (invalid_phone, invalid_config, network_error, timeout, invalid_response, http_error);
    message — описание;
    retry_after — через сколько секунд повторить (test_rate_limit, test_daily_limit, instance_create_limit,
    too_many_requests), иначе None;
    recipients — закреплённые номера тестового режима (test_recipients_limit), иначе None.
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        retry_after: Optional[int] = None,
        recipients: Optional[List[str]] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.recipients = recipients

    @property
    def is_test_mode_limit(self) -> bool:
        """Ограничение тестового режима: подключение не оплачено (после оплаты таких ошибок нет)."""
        return self.code in TEST_MODE_CODES

    def __repr__(self) -> str:
        return "NotificatorError(status=%d, code=%r, message=%r)" % (self.status, self.code, self.message)

    def __str__(self) -> str:
        return "%s (%d): %s" % (self.code, self.status, self.message)
