import unittest
from urllib.error import HTTPError, URLError
import os
from unittest.mock import patch
from flask import Flask
import v2_deepseek_review as review

class DeepSeekReviewTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(review.bp)
        self.client = app.test_client()
        self.headers = {"Origin": "https://localhost"}
        env = patch.dict(os.environ, {"V2_DEEPSEEK_TEST_ORIGIN": "https://localhost"})
        env.start()
        self.addCleanup(env.stop)

    def test_payload(self):
        p = review.payload("Вымышленный пример", "folder")
        self.assertEqual(p["model"], "gpt://folder/deepseek-v4.1-flash")
        self.assertEqual(p["temperature"], 0.3)
        self.assertEqual(p["max_tokens"], 8192)
        self.assertEqual(p["messages"][0]["content"], review.PROMPT.read_text(encoding="utf-8"))
        self.assertNotIn("reasoning_effort", p)

    def test_disabled(self):
        with patch.object(review, "enabled", return_value=False), patch.object(review, "generate") as call:
            r = self.client.post("/api/v2/owner-review", json={"message":"test","synthetic_consent":True}, headers=self.headers)
            self.assertEqual(r.status_code, 404)
            call.assert_not_called()

    def test_authenticated_consent_quota_and_reply(self):
        with patch.object(review, "enabled", return_value=True), patch.object(review.owner, "authorized", return_value=True), patch.object(review.owner, "reserve", return_value=(True,17)) as reserve, patch.object(review, "generate", return_value={"text":"Ответ","usage":{},"style_warning":False}) as call:
            r = self.client.post("/api/v2/owner-review", json={"message":"test"}, headers=self.headers)
            self.assertEqual(r.status_code, 400)
            reserve.assert_not_called()
            r = self.client.post("/api/v2/owner-review", json={"message":"test","synthetic_consent":True})
            self.assertEqual(r.status_code, 403)
            reserve.assert_not_called()
            r = self.client.post("/api/v2/owner-review", json={"message":"test","synthetic_consent":True}, headers=self.headers)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json["remaining"],17)
            call.assert_called_once_with("test")

    def test_no_access_and_exhaustion(self):
        data = {"message":"test","synthetic_consent":True}
        with patch.object(review, "enabled", return_value=True), patch.object(review.owner, "authorized", return_value=False), patch.object(review, "generate") as call:
            self.assertEqual(self.client.post("/api/v2/owner-review", json=data, headers=self.headers).status_code,404)
            call.assert_not_called()
        with patch.object(review, "enabled", return_value=True), patch.object(review.owner, "authorized", return_value=True), patch.object(review.owner, "reserve", return_value=(False,0)), patch.object(review, "generate") as call:
            self.assertEqual(self.client.post("/api/v2/owner-review", json=data, headers=self.headers).status_code,429)
            call.assert_not_called()

    def test_login_through_reverse_proxy(self):
        env = {"V2_OWNER_TEST_ENABLED":"1","V2_DEEPSEEK_TEST_ENABLED":"1",
               "PAYWALL_ENABLED":"0","YANDEX_API_KEY":"fake","YANDEX_FOLDER_ID":"fake",
               "V2_OWNER_TEST_SECRET":"a"*64,"VERCEL":"0"}
        with patch.dict(os.environ, env):
            page = self.client.get("/v2/owner-review")
            self.assertEqual(page.status_code, 200)
            self.assertEqual(page.headers["Referrer-Policy"], "same-origin")
            for origin in ("null", "https://evil.example", ""):
                r = self.client.post("/v2/owner-review", data={"secret":"a"*64},
                                     headers={"Origin":origin}, base_url="http://internal")
                self.assertEqual(r.status_code,403)
            r = self.client.post("/v2/owner-review", data={"secret":"a"*64},
                                 headers={"Origin":"https://localhost","Sec-Fetch-Site":"same-origin"},
                                 base_url="http://internal")
            self.assertEqual(r.status_code,302)
            self.assertEqual(r.headers["Location"],"/v2/owner-review")
            self.assertIn("Secure",r.headers["Set-Cookie"])
            self.assertIn("HttpOnly",r.headers["Set-Cookie"])

    def test_upstream_http_diagnostic(self):
        with patch.object(review, "enabled", return_value=True), patch.object(review.owner, "authorized", return_value=True), patch.object(review.owner, "reserve", return_value=(True,17)), patch.object(review, "generate", side_effect=HTTPError("https://example.invalid", 403, "PRIVATE", {}, None)):
            r = self.client.post("/api/v2/owner-review", json={"message":"test","synthetic_consent":True}, headers=self.headers)
            self.assertEqual(r.status_code,502)
            self.assertIn("403",r.json["error"])
            self.assertNotIn("PRIVATE",r.json["error"])
            self.assertEqual(r.json["remaining"],17)

    def test_generate_uses_120_second_timeout(self):
        with patch.dict(os.environ, {"YANDEX_API_KEY": "fake", "YANDEX_FOLDER_ID": "fake"}), patch.object(review, "urlopen", side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError):
                review.generate("test")
            call.assert_called_once()
            self.assertEqual(call.call_args.kwargs["timeout"], 120)

    def test_network_diagnostic(self):
        for exc, expected in ((TimeoutError(), "120 секунд"), (URLError(TimeoutError()), "120 секунд"), (URLError("PRIVATE"), "Сетевая ошибка")):
            with self.subTest(exc=type(exc).__name__), patch.object(review, "enabled", return_value=True), patch.object(review.owner, "authorized", return_value=True), patch.object(review.owner, "reserve", return_value=(True,17)), patch.object(review, "generate", side_effect=exc) as call:
                r = self.client.post("/api/v2/owner-review", json={"message":"test","synthetic_consent":True}, headers=self.headers)
                self.assertEqual(r.status_code,502)
                self.assertIn(expected,r.json["error"])
                self.assertNotIn("PRIVATE",r.json["error"])
                self.assertEqual(r.json["remaining"],17)
                call.assert_called_once()

    def test_truncated_response(self):
        with self.assertRaises(ValueError):
            review.parse_reply({"choices":[{"finish_reason":"length","message":{"content":"partial"}}]})
        r=review.parse_reply({"choices":[{"finish_reason":"stop","message":{"content":"Разбор","reasoning_content":"private"}}],"usage":{"prompt_tokens":10,"completion_tokens":12,"total_tokens":22,"completion_tokens_details":{"reasoning_tokens":8}}})
        self.assertEqual(r["text"],"Разбор")
        self.assertEqual(r["usage"]["reasoning_tokens"],8)
        self.assertNotIn("reasoning_content",r)
