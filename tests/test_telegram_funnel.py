import os
import unittest
from unittest.mock import patch
from flask import Flask
from telegram_funnel import bp, handle_update, is_member

class TelegramFunnelTest(unittest.TestCase):
    def test_membership(self):
        for status in ("creator", "administrator", "member"):
            self.assertTrue(is_member({"status": status}))
        for status in ("left", "kicked", "restricted"):
            self.assertFalse(is_member({"status": status}))
        self.assertTrue(is_member({"status": "restricted", "is_member": True}))

    def test_callback_gate(self):
        update = {"callback_query": {"id": "test", "data": "check_subscription", "from": {"id": 123}, "message": {"chat": {"type": "private", "id": 123}}}}
        for status in ("left", "member"):
            calls = []
            def call(method, payload):
                calls.append((method, payload))
                return {"status": status}
            handle_update(update, call)
            self.assertEqual(calls[0][0], "getChatMember")
            self.assertEqual("990 ₽" in calls[-1][1]["text"], status == "member")
        update["callback_query"]["message"]["chat"]["id"] = 456
        calls = []
        handle_update(update, lambda *args: calls.append(args))
        self.assertEqual(calls, [])

    def test_webhook_guards(self):
        app = Flask(__name__)
        app.register_blueprint(bp)
        client = app.test_client()
        with patch.dict(os.environ, {"TELEGRAM_FUNNEL_ENABLED": "0"}, clear=True):
            self.assertEqual(client.post("/api/telegram/webhook", json={}).status_code, 503)
        with patch.dict(os.environ, {"TELEGRAM_FUNNEL_ENABLED": "1", "TELEGRAM_BOT_TOKEN": "123:fake", "TELEGRAM_WEBHOOK_SECRET": "x"*32}, clear=True):
            self.assertEqual(client.post("/api/telegram/webhook", json={}).status_code, 403)
            self.assertEqual(client.post("/api/telegram/webhook", json={}, headers={"X-Telegram-Bot-Api-Secret-Token": "x"*32}).status_code, 200)

if __name__ == "__main__":
    unittest.main()
