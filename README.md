# notificator-python — Python SDK для Notificator

Официальный SDK [Notificator](https://notificator.org) для Python: отправка сообщений WhatsApp через API,
состояние номера, QR для привязки и проверка подписи вебхуков.

- Python 3.9+.
- Ноль зависимостей: только стандартная библиотека (`urllib`, `hmac`).

## Установка

```bash
pip install notificator-sdk
```

Импорт — `notificator_sdk` (имя пакета на PyPI — `notificator-sdk`):

```python
import notificator_sdk
```

## Настройка

ID подключения и API-токен — в кабинете, на странице подключения. Храните их в переменных окружения, не в коде:

```bash
NOTIFICATOR_API_URL=https://server.notificator.org   # можно не задавать — это адрес по умолчанию
NOTIFICATOR_ID_INSTANCE=1100000001
NOTIFICATOR_API_TOKEN=...
```

```python
import os
from notificator_sdk import Notificator

notificator = Notificator(
    id_instance=os.environ["NOTIFICATOR_ID_INSTANCE"],
    api_token=os.environ["NOTIFICATOR_API_TOKEN"],
    api_url=os.environ.get("NOTIFICATOR_API_URL"),  # по умолчанию https://server.notificator.org
    timeout=30,  # секунды, по умолчанию 30
    wait_on_test_rate_limit=False,  # тестовый режим: при test_rate_limit подождать и повторить (см. ниже)
)
```

## Отправка сообщения

```python
result = notificator.send_message("+996 555 123-456", "Здравствуйте! Ваш заказ готов.")
print(result["idMessage"])
```

Номер — в любом виде: `+996 555 123-456`, `(996) 555-123-456`, `996555123456` или готовый `chatId`
`996555123456@c.us`. SDK сам приводит его к формату сервера; неверный номер (меньше 8 или больше 15 цифр, буквы)
— ошибка `invalid_phone` ещё до запроса. Текст — от 1 до 20 000 символов.

Без оплаты отправка и проверка номера работают в [тестовом режиме](#тестовый-режим) — с ограничениями; после оплаты ограничений нет.

## Состояние номера и привязка

```python
import base64

state = notificator.get_state()["stateInstance"]  # "notAuthorized" | "starting" | "authorized"

qr = notificator.get_qr()
if qr["type"] == "qrCode":
    png = base64.b64decode(qr["message"])  # картинка QR

exists = notificator.check_whatsapp("+996 555 123-456")["existsWhatsapp"]
notificator.logout()  # отвязать номер
```

| Метод | Что делает | Без оплаты |
|---|---|---|
| `get_state()` | состояние номера | работает |
| `get_qr()` | QR для привязки (обновляется примерно каждые 20 с) | работает |
| `logout()` | отвязать номер | работает |
| `check_whatsapp(phone)` | есть ли номер в WhatsApp | тестовый режим |
| `send_message(to, text)` | отправить текст | тестовый режим |

Ответы — обычные `dict`, их форма описана типами `TypedDict` (`StateResponse`, `SendMessageResponse`, …).

## Вебхуки

Адрес вебхука, события и секрет подписи настраиваются в кабинете. Каждый запрос подписан: заголовок
`X-Notificator-Signature: sha256=<hex>` — HMAC-SHA256 тела секретом. Проверяйте подпись по **сырому** телу,
до разбора JSON.

FastAPI:

```python
import json
import os

from fastapi import FastAPI, HTTPException, Request
from notificator_sdk import SIGNATURE_HEADER, Webhook, verify_webhook

app = FastAPI()


@app.post("/notificator/webhook")
async def notificator_webhook(request: Request):
    raw = await request.body()
    if not verify_webhook(raw, request.headers.get(SIGNATURE_HEADER), os.environ["NOTIFICATOR_WEBHOOK_SECRET"]):
        raise HTTPException(status_code=401)
    event: Webhook = json.loads(raw)
    if event["typeWebhook"] == "incomingMessageReceived":
        print(event["senderData"]["chatId"], event["messageData"])
    elif event["typeWebhook"] == "outgoingMessageStatus":
        print(event["idMessage"], event["status"])  # delivered | read
    elif event["typeWebhook"] == "stateInstanceChanged":
        print(event["stateInstance"])
    return {"ok": True}  # отвечайте быстро: таймаут доставки — 10 с
```

Во Flask — то же самое с `request.get_data()` вместо `await request.body()`.

Типы событий: `IncomingMessageWebhook`, `OutgoingMessageStatusWebhook`, `StateInstanceChangedWebhook`,
`TestWebhook` (кнопка «Проверить вебхук» в кабинете) и общий `Webhook`.

## Тестовый режим

Пока подключение не оплачено, API работает **бесплатно и без срока**, но с ограничениями — на каждое подключение:

| Правило | Значение | Ошибка |
|---|---|---|
| Получатели | первые **3** разных номера, на которые сообщение **ушло**, закрепляются; на другие — нельзя | `403 test_recipients_limit` |
| Интервал | не чаще **1 запроса в 15 с** — `send_message` и `check_whatsapp` вместе | `429 test_rate_limit` |
| В сутки | не больше **100** запросов (сутки по Бишкеку) | `429 test_daily_limit` |

- Номер закрепляется только после успешной отправки: `not_on_whatsapp`, `send_failed` и другие ошибки места не занимают.
- Интервал и суточный предел тратит **любая попытка**, дошедшая до сервера, — в том числе отказ
  `test_recipients_limit` и ошибки WhatsApp. Неверный номер и пустой текст SDK отклоняет до запроса — они не тратятся.
- `check_whatsapp` номера не закрепляет, но входит в интервал и предел.
- Закреплённые номера не меняются (сбросить может только поддержка). После оплаты ограничений нет; подписка
  закончилась — снова тестовый режим с теми же номерами.
- Тестовое сообщение из кабинета считается по тем же правилам и счётчикам.
- К сообщениям ничего не добавляется — уходит ровно ваш текст.

**Как отличить от боевой ошибки.** Коды `test_*` приходят только у неоплаченного подключения — у ошибки
`err.is_test_mode_limit` истинно. Все остальные ошибки такие же, как после оплаты. В ошибке есть `retry_after` (через сколько
секунд можно снова) и `recipients` (закреплённые номера).

**Подождать и повторить.** Параметр клиента `wait_on_test_rate_limit=True` (по умолчанию выключен): при `test_rate_limit` SDK ждёт
`retry_after` секунд и повторяет запрос **один раз**. Если и повтор упёрся в интервал, ошибка возвращается вам.
`test_daily_limit` и `test_recipients_limit` не повторяются никогда — ожидание их не исправит.

```python
import os
from notificator_sdk import Notificator, NotificatorError

notificator = Notificator(
    os.environ["NOTIFICATOR_ID_INSTANCE"],
    os.environ["NOTIFICATOR_API_TOKEN"],
    wait_on_test_rate_limit=True,  # при test_rate_limit подождать retry_after секунд и повторить один раз
)

try:
    notificator.send_message(phone, text)
except NotificatorError as err:
    if not err.is_test_mode_limit:
        raise
    if err.code == "test_recipients_limit":
        print("Тестовый режим: можно только на", err.recipients)  # ["996555123456", …]
    else:
        print(f"Тестовый режим: повторите через {err.retry_after} с")  # test_rate_limit, test_daily_limit
```

## Ошибки

Все ошибки — `NotificatorError` с полями `status` (HTTP-статус; `0` — ответа не было), `code` и `message`.
API-токен в текст ошибки и в `repr` клиента не попадает.

```python
from notificator_sdk import NotificatorError

try:
    notificator.send_message(phone, text)
except NotificatorError as err:
    if err.code == "not_on_whatsapp":
        ...  # номера нет в WhatsApp — повтор не поможет
    raise
```

| `code` | `status` | Что значит |
|---|---|---|
| `unauthorized` | 401 | неверный ID подключения или токен |
| `account_blocked` | 403 | аккаунт заблокирован — напишите в поддержку |
| `not_authorized` | 409 | номер не привязан или ещё не подключился |
| `not_on_whatsapp` | 400 | номера нет в WhatsApp |
| `invalid_request` | 400 | неверный номер или текст (пустой, длиннее 20 000 символов) |
| `unsupported_chat` | 400 | отправка в такой чат пока не поддерживается (группы) |
| `invalid_chat_type` | 400 | неизвестный тип чата |
| `chat_type_disabled` | 400 | тип чата выключен администрацией |
| `test_recipients_limit` | 403 | тестовый режим: только 3 закреплённых номера — они в `recipients` |
| `test_rate_limit` | 429 | тестовый режим: не чаще 1 запроса в 15 с — повторить через `retry_after` секунд |
| `test_daily_limit` | 429 | тестовый режим: 100 запросов за сутки исчерпаны — `retry_after` до полуночи по Бишкеку |
| `send_failed` | 502 | WhatsApp не принял запрос — можно повторить позже |
| `internal` | 500 | ошибка сервера |
| `invalid_phone` | 0 | неверный номер — запрос не отправлялся |
| `network_error` | 0 | сеть недоступна |
| `timeout` | 0 | нет ответа за `timeout` |
| `invalid_response` | — | ответ сервера не JSON |
| `http_error` | — | другой ответ с ошибкой без кода |

`retry_after` заполняется из поля `retryAfter` ответа или заголовка `Retry-After`. Код `instance_create_limit` (429, не больше 3 новых подключений в сутки) бывает только при создании подключения в кабинете — методы SDK его не возвращают.

### Повторы

SDK сам не повторяет запросы (кроме `test_rate_limit` с опцией `wait_on_test_rate_limit` — см. «Тестовый режим»). Повторять имеет смысл только `send_failed`, `network_error` и `timeout` — с паузой
и ограниченным числом попыток. Остальные ошибки повтор не исправит.

Учтите: при `timeout` и `network_error` сервер мог успеть отправить сообщение — повтор может прислать его дважды.

```python
import time

RETRYABLE = {"send_failed", "network_error", "timeout"}


def send_with_retry(to, text, attempts=3):
    for i in range(1, attempts + 1):
        try:
            return notificator.send_message(to, text)
        except NotificatorError as err:
            if err.code not in RETRYABLE or i == attempts:
                raise
            time.sleep(2 * i)  # 2 с, 4 с, …
```

## Лицензия

MIT

## Другие языки и документация

- Node.js — https://github.com/notificator-org/notificator-node (`npm install notificator-sdk`)
- Python — https://github.com/notificator-org/notificator-python (`pip install notificator-sdk`)
- Go — https://github.com/notificator-org/notificator-go (`go get github.com/notificator-org/notificator-go`)
- Документация API — https://notificator.org/developers/
