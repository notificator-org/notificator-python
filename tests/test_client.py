"""Тесты SDK на поддельном HTTP-сервере: пути и тела запросов, номера, ошибки, токен, подпись вебхуков."""

import hashlib
import hmac
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from notificator_sdk import Notificator, NotificatorError, parse_retry_after, to_chat_id, to_digits, verify_webhook

TOKEN = "tok3n-s3cr3t-value"


class FakeServer:
    """Отвечает по очереди заданными ответами и запоминает запросы."""

    def __init__(self, replies, hang=False):
        self.replies = list(replies)
        self.seen = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self):
                if hang:
                    threading.Event().wait(1)
                    return
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                outer.seen.append(
                    {"method": self.command, "path": self.path, "body": json.loads(raw) if raw else None,
                     "type": self.headers.get("Content-Type")}
                )
                reply = outer.replies.pop(0) if outer.replies else (200, {})
                status, payload = reply[0], reply[1]
                extra = reply[2] if len(reply) > 2 else {}  # заголовки ответа
                data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
                self.send_response(status)
                for k, v in extra.items():
                    self.send_header(k, v)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _handle

            def log_message(self, *args):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class ClientTest(unittest.TestCase):
    def test_paths_and_bodies(self):
        srv = FakeServer([
            (200, {"stateInstance": "authorized"}),
            (200, {"type": "alreadyLogged", "message": "instance account already authorized"}),
            (200, {"isLogout": True}),
            (200, {"existsWhatsapp": True}),
            (200, {"idMessage": "3EB0"}),
            (200, {"idMessage": "3EB1"}),
        ])
        self.addCleanup(srv.close)
        n = Notificator(1100000001, TOKEN, api_url=srv.url + "/")
        self.assertEqual(n.get_state(), {"stateInstance": "authorized"})
        self.assertEqual(n.get_qr()["type"], "alreadyLogged")
        self.assertEqual(n.logout(), {"isLogout": True})
        self.assertEqual(n.check_whatsapp("+996 555 123-456"), {"existsWhatsapp": True})
        self.assertEqual(n.send_message("+996 (555) 123-456", "Здравствуйте!"), {"idMessage": "3EB0"})
        n.send_message("996555123456@c.us", "Ещё")
        p = "/waInstance1100000001"
        self.assertEqual(
            ["%s %s" % (r["method"], r["path"]) for r in srv.seen],
            [
                "GET %s/getStateInstance/%s" % (p, TOKEN),
                "GET %s/qr/%s" % (p, TOKEN),
                "GET %s/logout/%s" % (p, TOKEN),
                "POST %s/checkWhatsapp/%s" % (p, TOKEN),
                "POST %s/sendMessage/%s" % (p, TOKEN),
                "POST %s/sendMessage/%s" % (p, TOKEN),
            ],
        )
        self.assertIsNone(srv.seen[0]["body"])
        self.assertEqual(srv.seen[3]["body"], {"phoneNumber": 996555123456})
        self.assertEqual(srv.seen[3]["type"], "application/json")
        self.assertEqual(srv.seen[4]["body"], {"chatId": "996555123456@c.us", "message": "Здравствуйте!"})
        self.assertEqual(srv.seen[5]["body"], {"chatId": "996555123456@c.us", "message": "Ещё"})

    def test_phone_normalization(self):
        self.assertEqual(to_digits("+996 555 123-456"), "996555123456")
        self.assertEqual(to_digits("(996) 555-123-456"), "996555123456")
        self.assertEqual(to_digits(996555123456), "996555123456")
        self.assertEqual(to_digits("996555123456@c.us"), "996555123456")
        self.assertEqual(to_chat_id("+7 (914) 764-14-79"), "79147641479@c.us")
        self.assertEqual(to_chat_id("120363000000000000@g.us"), "120363000000000000@g.us")
        for bad in ["", "1234567", "1234567890123456", "+996 555 12x 456", "996.555.123.456", True, 1.5]:
            with self.assertRaises(NotificatorError) as cm:
                to_digits(bad)
            self.assertEqual((cm.exception.code, cm.exception.status), ("invalid_phone", 0), bad)

        srv = FakeServer([])
        self.addCleanup(srv.close)
        n = Notificator("7", TOKEN, api_url=srv.url)
        with self.assertRaises(NotificatorError) as cm:
            n.send_message("12-34", "текст")
        self.assertEqual(cm.exception.code, "invalid_phone")
        with self.assertRaises(NotificatorError) as cm:
            n.check_whatsapp("abc")
        self.assertEqual(cm.exception.code, "invalid_phone")
        with self.assertRaises(NotificatorError) as cm:
            n.send_message("996555123456", "   ")
        self.assertEqual(cm.exception.code, "invalid_request")
        self.assertEqual(srv.seen, [], "запросов быть не должно")

    def test_errors_without_token(self):
        srv = FakeServer([
            (403, {"code": "account_blocked", "error": "account is blocked, contact support"}),
            (409, {"code": "not_authorized", "error": "phone number is not linked " + TOKEN}),
            (502, "<html>bad gateway</html>"),
            (200, "not json"),
        ])
        n = Notificator(42, TOKEN, api_url=srv.url)
        errs = []
        for call in (lambda: n.send_message("996555123456", "x"), n.get_state, n.get_state, n.get_state):
            with self.assertRaises(NotificatorError) as cm:
                call()
            errs.append(cm.exception)
        self.assertEqual((errs[0].status, errs[0].code, errs[0].message), (403, "account_blocked", "account is blocked, contact support"))
        self.assertFalse(errs[0].is_test_mode_limit)
        self.assertEqual((errs[1].status, errs[1].code), (409, "not_authorized"))
        self.assertEqual((errs[2].status, errs[2].code), (502, "http_error"))
        self.assertEqual((errs[3].status, errs[3].code), (200, "invalid_response"))
        for e in errs:
            self.assertNotIn(TOKEN, "%s %r %s" % (e, e, e.message))
            self.assertIsNone(e.__cause__)
        self.assertNotIn(TOKEN, "%s %r" % (n, n))
        srv.close()
        # Сервера нет: сетевая ошибка без токена.
        n = Notificator(42, TOKEN, api_url=srv.url, timeout=2)
        with self.assertRaises(NotificatorError) as cm:
            n.get_state()
        self.assertEqual((cm.exception.status, cm.exception.code), (0, "network_error"))
        self.assertNotIn(TOKEN, str(cm.exception))

    def test_timeout(self):
        srv = FakeServer([], hang=True)
        self.addCleanup(srv.close)
        n = Notificator(1, TOKEN, api_url=srv.url, timeout=0.2)
        with self.assertRaises(NotificatorError) as cm:
            n.get_state()
        self.assertEqual((cm.exception.status, cm.exception.code), (0, "timeout"))

    def test_bad_config(self):
        with self.assertRaises(NotificatorError):
            Notificator("abc", TOKEN)
        with self.assertRaises(NotificatorError):
            Notificator(1, "")
        self.assertEqual(Notificator(1, TOKEN).api_url, "https://server.notificator.org")


class TestModeTest(unittest.TestCase):
    def test_errors(self):
        srv = FakeServer([
            (403, {"code": "test_recipients_limit", "error": "only 3", "recipients": ["996555000001", "996555000002", "996555000003"]}),
            (429, {"code": "test_rate_limit", "error": "15 s", "retryAfter": 11}, {"Retry-After": "11"}),
            (429, {"code": "test_daily_limit", "error": "100 per day"}, {"Retry-After": "3600"}),
            (429, {"code": "instance_create_limit", "error": "3 per day", "retryAfter": 86000}),
            (409, {"code": "not_authorized", "error": "not linked"}),
        ])
        self.addCleanup(srv.close)
        n = Notificator(1, TOKEN, api_url=srv.url)
        errs = []
        for call in (lambda: n.send_message("996555000004", "x"), lambda: n.send_message("996555000001", "x"),
                     lambda: n.check_whatsapp("996555000001"), n.get_state, n.get_state):
            with self.assertRaises(NotificatorError) as cm:
                call()
            errs.append(cm.exception)
        e1, e2, e3, e4, e5 = errs
        self.assertEqual((e1.status, e1.code, e1.is_test_mode_limit, e1.retry_after), (403, "test_recipients_limit", True, None))
        self.assertEqual(e1.recipients, ["996555000001", "996555000002", "996555000003"])
        self.assertEqual((e2.status, e2.code, e2.retry_after, e2.is_test_mode_limit), (429, "test_rate_limit", 11, True))
        self.assertEqual((e3.code, e3.retry_after), ("test_daily_limit", 3600))  # только из заголовка
        self.assertEqual((e4.code, e4.retry_after, e4.is_test_mode_limit), ("instance_create_limit", 86000, False))
        self.assertEqual((e5.code, e5.retry_after, e5.recipients, e5.is_test_mode_limit), ("not_authorized", None, None, False))

    def test_parse_retry_after(self):
        self.assertEqual(parse_retry_after(None, "7"), 7)
        self.assertEqual(parse_retry_after(2.2, "7"), 3)  # тело важнее, округление вверх
        self.assertEqual(parse_retry_after(None, "Thu, 03 Dec 2026 10:00:30 GMT", now=1796292000.0), 30)
        self.assertIsNone(parse_retry_after(None, "завтра"))
        self.assertIsNone(parse_retry_after(None, None))
        self.assertIsNone(parse_retry_after(True, None))

    def test_wait_on_rate_limit(self):
        rate = (429, {"code": "test_rate_limit", "error": "wait", "retryAfter": 9}, {"Retry-After": "9"})
        slept = []

        def client(srv, wait):
            n = Notificator(1, TOKEN, api_url=srv.url, wait_on_test_rate_limit=wait)
            n._sleep = slept.append
            return n

        # Выключено (по умолчанию): ошибка сразу, один запрос.
        srv = FakeServer([rate, (200, {"idMessage": "A"})])
        self.addCleanup(srv.close)
        with self.assertRaises(NotificatorError) as cm:
            client(srv, False).send_message("996555000001", "x")
        self.assertEqual((cm.exception.code, len(srv.seen), slept), ("test_rate_limit", 1, []))
        # Включено: пауза 9 с, повтор — успех.
        srv = FakeServer([rate, (200, {"idMessage": "B"})])
        self.addCleanup(srv.close)
        self.assertEqual(client(srv, True).send_message("996555000001", "x"), {"idMessage": "B"})
        self.assertEqual((len(srv.seen), slept), (2, [9]))
        # Повтор тоже упёрся в интервал — второй раз не ждём.
        slept.clear()
        srv = FakeServer([rate, rate, (200, {"idMessage": "C"})])
        self.addCleanup(srv.close)
        with self.assertRaises(NotificatorError) as cm:
            client(srv, True).check_whatsapp("996555000001")
        self.assertEqual((cm.exception.code, len(srv.seen), slept), ("test_rate_limit", 2, [9]))
        # Суточный предел и чужие номера не повторяются даже с опцией.
        slept.clear()
        srv = FakeServer([
            (429, {"code": "test_daily_limit", "error": "day", "retryAfter": 5}),
            (403, {"code": "test_recipients_limit", "error": "3", "recipients": []}),
            (200, {"idMessage": "D"}),
        ])
        self.addCleanup(srv.close)
        n = client(srv, True)
        for to, code in (("996555000001", "test_daily_limit"), ("996555000009", "test_recipients_limit")):
            with self.assertRaises(NotificatorError) as cm:
                n.send_message(to, "x")
            self.assertEqual(cm.exception.code, code)
        self.assertEqual((len(srv.seen), slept), (2, []))


class WebhookTest(unittest.TestCase):
    def test_verify(self):
        secret = "whsec"
        body = b'{"typeWebhook":"stateInstanceChanged","stateInstance":"authorized"}'
        sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_webhook(body, sig, secret))
        self.assertTrue(verify_webhook(body.decode(), "sha256=" + sig[7:].upper(), secret))
        self.assertFalse(verify_webhook(body + b" ", sig, secret))
        self.assertFalse(verify_webhook(body, sig, "other"))
        self.assertFalse(verify_webhook(body, "sha256=" + "0" * 64, secret))
        self.assertFalse(verify_webhook(body, sig[7:], secret))
        self.assertFalse(verify_webhook(body, "", secret))
        self.assertFalse(verify_webhook(body, None, secret))
        self.assertFalse(verify_webhook(body, sig, ""))
        self.assertFalse(verify_webhook(body, "sha256=ёж", secret))


if __name__ == "__main__":
    unittest.main()
