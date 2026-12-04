"""Offline synthetic data only. No paid network, mail, AI or real PostgreSQL."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash
import v2_feedback_routes as api
from v2_feedback_store import Store, Entry, Conflict
from v2_feedback_lifecycle import MIN_DELAY, TARGET_DELAY

ORIGIN = {"Origin": "https://localhost", "Sec-Fetch-Site": "same-origin"}
URL = "https://localhost"
BASE = "/api/v2/feedback"


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = create_engine("sqlite:///" + str(Path(self.tmp.name)/"test.sqlite"), hide_parameters=True)
        self.addCleanup(self.engine.dispose)
        self.db = Store(self.engine, Fernet.generate_key(), b"x"*32)
        self.cfg = ("test", b"", b"", generate_password_hash("synthetic-author-password"), "test-v1", 86400*30)
        self.ts = 100000
        app = Flask(__name__)
        app.register_blueprint(api.bp)
        app.register_blueprint(api.ui)
        self.client = app.test_client()
        self.author = app.test_client()
        for name, value in (("settings", self.cfg), ("store", self.db)):
            p = patch.object(api, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(api, "now", side_effect=lambda: self.ts)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(api.paid, "session_email", side_effect=lambda token: {"A":"a@example.invalid","B":"b@example.invalid"}.get(token))
        p.start()
        self.addCleanup(p.stop)
        self.client.set_cookie(api.paid.COOKIE_NAME, "A", domain="localhost")
        self.data = {"request_id":"synthetic-request-001", "source":"follow:0-0", "answer":"Вымышленный ответ",
                     "consent":True, "policy_version":"test-v1", "urgent":False}

    def call(self, method, path, data=None, client=None, headers=ORIGIN):
        return (client or self.client).open(BASE+path, method=method, json=data, headers=headers, base_url=URL)

    def create(self):
        r = self.call("POST", "/requests", self.data)
        self.assertEqual(r.status_code, 201)
        return r.json["id"]

    def login(self):
        r = self.call("POST", "/author/login", {"password":"synthetic-author-password"}, self.author)
        self.assertEqual(r.status_code, 200)
        for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(flag, r.headers["Set-Cookie"])
        return r

    def test_gated_review_quota_from_verified_order(self):
        with patch.object(api, "quota_enabled", return_value=True), patch.object(api.paid, "verified_review_order", return_value=None) as order:
            self.assertFalse(self.call("GET", "/status").json["review_quota"]["initialized"])
            self.assertEqual(self.call("POST", "/requests", self.data).status_code, 409)
            order.return_value = ("synthetic-confirmed-order", 99000)
            self.assertEqual(self.call("GET", "/status").json["review_quota"]["remaining"], 20)
            self.assertEqual(self.call("POST", "/requests", {**self.data, "consent": False}).status_code, 400)
            self.assertEqual(self.call("GET", "/status").json["review_quota"]["remaining"], 20)
            id = self.create()
            self.assertEqual(self.call("POST", "/requests", self.data).json["id"], id)
            self.assertEqual(self.call("GET", "/status").json["review_quota"]["remaining"], 19)

    def test_simulator_review_source_and_explicit_consent(self):
        catalog = api.source_catalog()
        self.assertIn("Я уже забронировала отпуск", catalog["sim:0-0:0:start"]["question"])
        self.assertIn("Мне надо понимать", catalog["sim:0-0:1:0"]["question"])
        self.assertIn("sim:0-0:2:-1", catalog)
        self.assertNotIn("sim:0-0:0:-1", catalog)
        data = {**self.data, "source": "sim:0-0:1:0"}
        self.assertEqual(self.call("POST", "/requests", {**data, "consent": False}).status_code, 400)
        self.assertEqual(self.call("POST", "/requests", data).status_code, 201)

    def test_isolation_and_consent(self):
        self.assertEqual(self.call("POST", "/requests", {**self.data,"consent":False}).status_code, 400)
        self.assertEqual(self.call("POST", "/requests", {**self.data,"policy_version":"wrong"}).status_code, 400)
        self.assertEqual(self.call("POST", "/requests", self.data, headers={}).status_code, 403)
        id = self.create()
        self.assertEqual(self.call("POST", "/requests", self.data).json["id"], id)
        self.assertEqual(self.call("POST", "/requests", {**self.data,"answer":"Другой"}).status_code, 409)
        self.assertEqual(self.call("GET", "/author/queue").status_code, 401)
        self.assertEqual(self.call("POST", "/author/requests/"+id+"/approve", {"text":"fake","confirm":True,"consultation_invited":False}).status_code, 401)
        self.client.set_cookie(api.paid.COOKIE_NAME, "B", domain="localhost")
        self.assertEqual(self.call("GET", "/requests/"+id).status_code, 404)
        self.assertEqual(self.call("DELETE", "/requests/"+id).status_code, 404)
        self.assertEqual(self.call("GET", "/requests").json["items"], [])
        self.client.delete_cookie(api.paid.COOKIE_NAME, domain="localhost")
        self.assertEqual(self.call("GET", "/requests").status_code, 401)

    def test_author_and_release(self):
        id = self.create()
        self.login()
        self.assertEqual(self.call("GET", "/author/queue", client=self.author).json["items"][0]["id"], id)
        detail = self.call("GET", "/author/requests/"+id, client=self.author).json
        self.assertEqual(detail["payload"]["answer"], self.data["answer"])
        self.assertNotIn("owner", detail)
        body = {"text":"Проверенный учебный разбор","confirm":True,"consultation_invited":False}
        path = "/author/requests/"+id+"/approve"
        self.assertEqual(self.call("POST", path, {**body,"confirm":False}, self.author).status_code, 400)
        self.assertEqual(self.call("POST", path, {**body,"consultation_invited":True}, self.author).status_code, 400)
        self.assertEqual(self.call("POST", path, body, self.author).status_code, 200)
        self.assertEqual(self.call("POST", path, body, self.author).status_code, 409)
        self.ts += MIN_DELAY-1
        view = self.call("GET", "/requests/"+id).json
        self.assertEqual(view["status"], "approved_waiting")
        self.assertNotIn("text", view)
        self.assertNotIn("signature", view)
        self.ts += 1
        view = self.call("GET", "/requests/"+id).json
        self.assertEqual(view["status"], "available")
        self.assertEqual(view["signature"], "Отвечает автор курса Семён Чайка")
        self.assertEqual(view["text"], body["text"])
        self.assertEqual(self.call("POST", "/author/logout", {}, self.author).status_code, 200)
        self.assertEqual(self.call("GET", "/author/queue", client=self.author).status_code, 401)

    def test_ai_draft_requires_consent_and_author_and_never_approves(self):
        ordinary = self.create()
        with patch.object(api.review_ai, "ready", return_value=True), patch.object(api.review_ai, "draft", return_value="Учебный черновик") as generate:
            self.data = {**self.data, "request_id": "synthetic-request-ai-002", "ai_consent": True}
            ai = self.create()
            path = "/author/requests/" + ai + "/draft"
            self.assertEqual(self.call("POST", path, {}).status_code, 401)
            self.login()
            self.assertEqual(self.call("POST", "/author/requests/"+ordinary+"/draft", {}, self.author).status_code, 409)
            generate.assert_not_called()
            self.assertEqual(self.call("POST", path, {}, self.author).json["draft"], "Учебный черновик")
            generate.assert_called_once_with(api.source_catalog()[self.data["source"]], self.data["answer"])
            self.assertEqual(self.call("GET", "/requests/"+ai).json["status"], "pending")
            self.assertNotIn("signature", self.call("GET", "/requests/"+ai).json)
            self.assertEqual(self.call("DELETE", "/requests/"+ai).status_code, 200)
            self.assertEqual(self.call("POST", path, {}, self.author).status_code, 404)
        with patch.object(api.review_ai, "ready", return_value=False):
            self.assertEqual(self.call("POST", "/requests", self.data).status_code, 400)

    def test_delay_cancel_expire_and_encryption(self):
        id = self.create()
        with Session(self.engine) as db:
            row = db.get(Entry, id)
            self.assertNotIn(self.data["answer"].encode(), row.payload)
            self.assertNotEqual(row.owner, "a@example.invalid")
        self.ts += TARGET_DELAY
        view = self.call("GET", "/requests/"+id).json
        self.assertEqual(view["status"], "delayed")
        self.assertNotIn("signature", view)
        self.login()
        self.assertEqual(self.call("DELETE", "/requests/"+id).status_code, 200)
        self.assertEqual(self.call("GET", "/author/requests/"+id, client=self.author).status_code, 404)
        self.assertEqual(self.call("POST", "/requests", self.data).status_code, 409)
        with Session(self.engine) as db:
            row = db.get(Entry, id)
            self.assertIsNone(row.payload)
            self.assertIsNone(row.reply)
            self.assertIsNone(row.fingerprint)
        self.ts += 31*86400
        self.db.purge(self.ts)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(Entry, id))

    def test_urgent_and_disabled(self):
        self.assertEqual(self.call("POST", "/requests", {**self.data,"urgent":True}).status_code, 422)
        self.assertEqual(self.call("POST", "/requests", {**self.data,"answer":"Я хочу умереть"}).status_code, 422)
        self.assertEqual(self.call("GET", "/requests").json["items"], [])
        with patch.object(api, "settings", return_value=None):
            self.assertEqual(self.call("GET", "/status").status_code, 404)

    def test_pages_and_sources(self):
        r = self.call("GET", "/sources")
        self.assertEqual(r.status_code, 200)
        catalog = {x["id"]: x for x in r.json["items"]}
        self.assertIn("follow:11-9", catalog)
        self.assertEqual(catalog["survey:0"]["question"], "Мне трудно понять, чего я хочу.")
        self.assertEqual(catalog["map:0"]["question"], "Что повторяется в разных ситуациях?")
        self.assertEqual(catalog["guide:0:0"]["question"], "Что больше всего мешает изменить ситуацию?")
        self.assertIn("guide-field:2:5", catalog)
        self.assertEqual({key for key in catalog if key.startswith("map-field:")},
                         {f"map-field:{i}" for i in (0, 1, 2, 3, 4, 6, 7)})
        self.assertEqual(catalog["map-field:6"]["question"], "Рабочая гипотеза")
        self.assertEqual(catalog["map-field:7"]["question"], "Следующий шаг")
        self.assertEqual(self.call("POST", "/requests", {**self.data, "source":"journal:0"}).status_code, 400)
        for path in ("/v2/author", "/v2/feedback", "/v2/feedback-assets/feedback.js"):
            r = self.client.get(path, base_url=URL)
            self.assertEqual(r.status_code, 200)
            self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
            self.assertIn("no-store", r.headers["Cache-Control"])
            r.close()
        with patch.object(api, "settings", return_value=None):
            self.assertEqual(self.client.get("/v2/author", base_url=URL).status_code, 404)
            self.assertEqual(self.client.get("/v2/feedback", base_url=URL).status_code, 404)
        self.login()
        with patch.object(api, "settings", return_value=(*self.cfg[:3], generate_password_hash("changed"), *self.cfg[4:])):
            self.assertEqual(self.call("GET", "/author/queue", client=self.author).status_code, 401)

    def test_author_session_expiry_and_rate(self):
        self.login()
        self.ts += api.TTL
        self.assertEqual(self.call("GET", "/author/queue", client=self.author).status_code, 401)
        for _ in range(10):
            self.assertEqual(self.call("POST", "/author/login", {"password":"wrong"}, self.author).status_code, 401)
        self.assertEqual(self.call("POST", "/author/login", {"password":"wrong"}, self.author).status_code, 429)


if __name__ == "__main__":
    unittest.main()
