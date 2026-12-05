import unittest
import re
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from flask import Flask
import v2_trainer as v2

class V2Test(unittest.TestCase):
    def setUp(self):
        edition = patch.dict("os.environ", {"V2_AI_EDITION":"1"})
        edition.start()
        self.addCleanup(edition.stop)
        app = Flask(__name__, static_folder=None)
        app.register_blueprint(v2.bp)
        self.client = app.test_client()
        self.base = dict(mode="partner", case_id="0-0", message="Мне нужно время подумать.", consent=True, history=[], priority="Ясность")
    def call(self, **kw):
        return self.client.post("/api/v2/chat", json={**self.base, **kw})
    def test_course_plan_preview(self):
        page = self.client.get("/v2/plans")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for price in ("990 ₽", "490 ₽", "890 ₽", "1 290 ₽"):
            self.assertIn(price, html)
        for retired in ("399 ₽", "1 990 ₽", "2 990 ₽", "900 ₽", "1 300 ₽"):
            self.assertNotIn(retired, html)
        self.assertEqual(html.count('type="button" disabled'), 1)
        self.assertIn("20</p><strong>Авторских разборов включено", html)
        self.assertEqual(re.findall(r'data-addon="(\d+)"', html), ["10", "20", "30"])
        self.assertIn("Когда закончатся включённые", html)
        self.assertEqual(self.client.get("/v2/review-quota.js").status_code, 200)

    def test_data_and_routes(self):
        self.assertEqual(len(v2.scenarios()), 120)
        cases = v2.scenarios()
        self.assertEqual(len({c['title'] for c in cases.values()}), 120)
        self.assertTrue(all(len(c['options']) == 5 and len({o['text'] for o in c['options']}) == 5 for c in cases.values()))
        self.assertEqual(len({o['feedback'] for c in cases.values() for o in c['options']}), 600)
        self.assertTrue(all(f'{i}-{j}' in cases for i in range(12) for j in range(10)))
        html = (v2.ROOT / "index.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r"const data=(\{.*?\});\s*const \{chapters", html, re.S).group(1))
        # Individually authored follow-up material: completed chapters only.
        individual = [c["followUp"] for ch in data["chapters"] for c in ch["cases"] if "followUp" in c]
        self.assertEqual(len(individual), 120)
        self.assertEqual(len({f["question"] for f in individual}), len(individual))
        self.assertTrue(all(f["question"] and len(f["choices"]) == 5 and len({o["label"] for o in f["choices"]}) == 5 for f in individual))
        individual_choices = [o for f in individual for o in f["choices"]]
        for field in ("comment", "next"):
            self.assertTrue(all(o[field].strip() for o in individual_choices))
            self.assertEqual(len({o[field] for o in individual_choices}), len(individual_choices))
        self.assertEqual([len(c["tasks"]) for c in data["chapters"]], [10] * 12)
        tasks = [t for c in data["chapters"] for t in c["tasks"]]
        self.assertEqual(len({t["id"] for t in tasks}), 120)
        self.assertEqual(len({t["title"] for t in tasks}), 120)
        self.assertTrue(all(t["instruction"] and t["check"] and t["duration"] for t in tasks))
        self.assertTrue(all(t.get("safety") for t in data["chapters"][10]["tasks"]))
        self.assertEqual(sum(t.get("level") == "advanced" for t in tasks), 72)
        self.assertTrue(all(t["result"]["purpose"] and t["result"]["question"] for t in tasks))
        self.assertTrue(all(len(t["result"]["choices"]) == 5 for t in tasks))
        choices = [o for t in tasks for o in t["result"]["choices"]]
        self.assertTrue(all(o["label"] and o["comment"] and o["next"] for o in choices))
        self.assertEqual(len({o["comment"] for o in choices}), 600)
        self.assertEqual(len({o["next"] for o in choices}), 600)
        self.assertTrue(all(len({o["label"] for o in t["result"]["choices"]}) == 5 for t in tasks))
        self.assertIn("Здесь 48 базовых упражнений и 72 углублённых. Это не тест на правильность, это глубокий саморазбор. Начинай с основ и выбирай дополнительные задания по своим потребностям.", html)
        self.assertIn("data-task-result", html)
        self.assertIn("Рекомендация и следующий шаг", html)

        for i, chapter in enumerate(data["chapters"]):
            self.assertEqual([t["id"] for t in chapter["tasks"]], [f"{i}-{j}" for j in range(10)])
            self.assertTrue(all(t.get("level") != "advanced" for t in chapter["tasks"][:4]))
            self.assertTrue(all(t.get("level") == "advanced" and t.get("purpose") and t.get("category") for t in chapter["tasks"][4:]))
        reviews = [c["selfReview"] for c in data["chapters"]]
        self.assertEqual([len(q) for q in reviews], [2] * 12)
        answers = [o for review in reviews for q in review for o in q["choices"]]
        self.assertEqual(len(answers), 120)
        self.assertEqual(len({o["comment"] for o in answers}), 120)
        self.assertEqual(len({o["next"] for o in answers}), 120)
        for c in data["chapters"]:
            ids = {t["id"] for t in c["tasks"]}
            for q in c["selfReview"]:
                self.assertTrue(q["question"])
                self.assertEqual(len(q["choices"]), 5)
                self.assertEqual(len({o["label"] for o in q["choices"]}), len(q["choices"]))
                self.assertTrue(all(o["label"] and o["comment"] and o["next"] and (o["task"] is None or o["task"] in ids) for o in q["choices"]))
        self.assertEqual(reviews[2][0]["choices"][0]["label"], "Меня перестанут любить или отвергнут")
        self.assertIn("function reflectionConclusion", html)
        self.assertIn("reflectionAnswers", html)
        self.assertIn("data-reflection-submit", html)
        self.assertIn("data-reflection-exercise", html)
        self.assertIn("function portraitMap()", html)
        self.assertNotIn("map-unsafe", html)
        self.assertIn("function portraitSafety", html)
        with patch.object(v2.paid, "enabled", return_value=False):
            self.assertEqual(self.client.get("/v2").status_code, 200)
            self.assertEqual(self.client.get("/v2/cases").status_code, 200)
            self.assertEqual(self.client.get("/v2/exercises").status_code, 200)
            self.assertEqual(self.client.get("/v2/client.js").status_code, 200)
            self.assertFalse(self.client.get("/api/v2/status").json["available"])
    def test_author_intro_recording(self):
        import hashlib
        asset = v2.ROOT / "author-intro.m4a"
        raw = asset.read_bytes()
        self.assertEqual(len(raw), 1242974)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "7d33bee22d8dfa441edc95c4e2fc9eb27b040fe3ba419666ec4fac67055b54e1")
        with patch.object(v2.paid, "enabled", return_value=False):
            with self.client.get("/v2/author-intro.m4a") as audio:
                self.assertEqual(audio.status_code, 200)
                self.assertEqual(audio.mimetype, "audio/mp4")
                self.assertEqual(audio.data, raw)
            with self.client.get("/v2/author-intro.m4a", headers={"Range": "bytes=0-31"}) as part:
                self.assertEqual(part.status_code, 206)
                self.assertEqual(part.data, raw[:32])
        with patch.object(v2.paid, "enabled", return_value=True), patch.object(v2.paid, "configured", return_value=True), patch.object(v2, "email_for_request", return_value=None):
            self.assertEqual(self.client.get("/v2/author-intro.m4a").status_code, 401)

    def test_chapter_audio_routes(self):
        # Synthetic bytes only: exercise access, missing assets and range behavior.
        with tempfile.TemporaryDirectory() as temp, patch.object(v2, "ROOT", Path(temp)):
            raw = b"synthetic audio route test" * 8
            for chapter in ("01", "02", "03", "04"):
                (Path(temp) / f"author-chapter-{chapter}.m4a").write_bytes(raw)
            with patch.object(v2.paid, "enabled", return_value=False):
                for chapter in ("01", "02", "03"):
                    url = f"/v2/author-chapter-{chapter}.m4a"
                    with self.client.head(url) as head:
                        self.assertEqual(head.status_code, 200)
                        self.assertEqual(head.mimetype, "audio/mp4")
                        self.assertEqual(head.data, b"")
                    with self.client.get(url, headers={"Range":"bytes=0-31"}) as part:
                        self.assertEqual(part.status_code, 206)
                        self.assertEqual(part.data, raw[:32])
                self.assertEqual(self.client.head("/v2/author-chapter-04.m4a").status_code, 404)
                (Path(temp) / "author-chapter-03.m4a").unlink()
                self.assertEqual(self.client.head("/v2/author-chapter-03.m4a").status_code, 404)
            with patch.object(v2.paid, "enabled", return_value=True), patch.object(v2.paid, "configured", return_value=True), patch.object(v2, "email_for_request", return_value=None):
                self.assertEqual(self.client.head("/v2/author-chapter-01.m4a").status_code, 401)

    def test_owner_mode_is_closed_by_default(self):
        with patch.dict("os.environ", {"V2_OWNER_TEST_ENABLED": "0"}):
            self.assertEqual(self.client.get("/v2/owner-test").status_code, 404)

    def test_owner_mode_auth_budget_and_safety(self):
        with tempfile.TemporaryDirectory() as temp:
            env = {"V2_OWNER_TEST_ENABLED": "1", "V2_OWNER_TEST_SECRET": "test-only-" + "x"*40,
                   "YANDEX_API_KEY": "not-a-real-key", "YANDEX_FOLDER_ID": "fake",
                   "PAYWALL_ENABLED": "0", "VERCEL": "0",
                   "V2_OWNER_TEST_DB": str(Path(temp) / "quota.sqlite")}
            with patch.dict("os.environ", env), patch.object(v2, "model_reply") as model:
                self.assertFalse(self.client.get("/api/v2/status").json["available"])
                self.assertEqual(self.call().status_code, 401)
                model.assert_not_called()
                self.assertEqual(self.client.post("/v2/owner-test", data={"secret": env["V2_OWNER_TEST_SECRET"]}).status_code, 403)
                res = self.client.post("/v2/owner-test", base_url="https://localhost",
                    headers={"Origin": "https://localhost"}, data={"secret": env["V2_OWNER_TEST_SECRET"]})
                self.assertEqual(res.status_code, 302)
                self.assertIn("HttpOnly", res.headers["Set-Cookie"])
                self.assertIn("Secure", res.headers["Set-Cookie"])
                self.assertEqual(self.client.get("/api/v2/status", base_url="https://localhost").json["remaining"], 18)
                model.return_value = {**{k:"Учебный ответ" for k in v2.KEYS}, "safety":False}
                for n in range(18):
                    r = self.client.post("/api/v2/chat", base_url="https://localhost", json=self.base)
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r.json["remaining"], 17-n)
                self.assertEqual(self.client.post("/api/v2/chat", base_url="https://localhost", json=self.base).status_code, 429)
                self.assertEqual(model.call_count, 18)
                res = self.client.post("/api/v2/chat", base_url="https://localhost", json={**self.base, "unsafe": True})
                self.assertTrue(res.json["safety"])
                self.assertEqual(model.call_count, 18)
                with patch.dict("os.environ", {"PAYWALL_ENABLED":"1"}):
                    self.assertFalse(v2.owner.enabled())

    def test_standalone_edition(self):
        with patch.dict("os.environ", {"V2_AI_EDITION":"0"}), patch.object(v2, "model_reply") as model:
            self.assertEqual(self.client.get("/api/v2/status").json["edition"], "standalone")
            self.assertEqual(self.client.get("/v2/owner-test").status_code, 404)
            self.assertEqual(self.call().status_code, 503)
            self.assertEqual(self.call(unsafe=True).status_code, 503)
            model.assert_not_called()
        js = (v2.ROOT / "client.js").read_text(encoding="utf-8")
        self.assertNotRegex(js, r"\bfetch\s*\(")
        self.assertIn("Разбор своей ситуации", js)
        self.assertIn("Репетиция разговора", js)
        self.assertNotIn("guide-unsafe", js)
        self.assertIn("safeFollowChoices", js)
        # Author removed result archiving; completion is recorded as a boolean only.
        self.assertNotIn("case-save", js)
        self.assertNotIn("case-continue", js)
        self.assertNotIn("Сохранить результат", js)
        self.assertIn('state.cases[chapter+"-"+caseId]=true;save()', js)
        html = (v2.ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("function persistentState(s)", html)
        self.assertIn("cases:progressOnlyCases(s)", html)
        self.assertIn("Он-лайн консультация", html)
        self.assertIn("catalogueView", js)
        self.assertNotIn('["catalog","☷","Все ситуации"]', js)
        self.assertIn('data-v="catalog"', js)

    def test_grouped_dialogue_structure_and_public_copy(self):
        html = (v2.ROOT / "index.html").read_text(encoding="utf-8")
        js = (v2.ROOT / "client.js").read_text(encoding="utf-8")
        start = js.index("const scenarios=") + len("const scenarios=")
        scenarios, _ = json.JSONDecoder().raw_decode(js[start:].lstrip())
        self.assertEqual({s["id"] for s in scenarios}, {f"{i}-{j}" for i in range(12) for j in range(10)})
        self.assertEqual(len(scenarios), 120)
        for scenario in scenarios:
            self.assertEqual(len(scenario["rounds"]), 3)
            self.assertEqual(len(scenario["own"]), 3)
            for round_options in scenario["rounds"]:
                self.assertEqual(len(round_options), 5)
                self.assertTrue(all(len(o) == 5 and all(isinstance(v, str) and v for v in o) for o in round_options))
            self.assertNotRegex(scenario["opening"], r"не проходи раунды|не продолжай тренажёр|местные экстренные службы")
        self.assertIn('data-sim-chapter', js)
        self.assertIn('data-life-questions', html)
        self.assertIn('data-author-bio', html)
        self.assertNotIn('data-current-learning-step', html)
        self.assertNotIn("Продолжить обучение", html)
        self.assertNotIn("если разговор возможен без угроз и давления", html)
        self.assertNotIn("не используй тренажёр", js.lower())
        self.assertIn("Он-лайн консультация", html)

    def test_about_author_wording(self):
        html = (v2.ROOT / "index.html").read_text(encoding="utf-8")
        about = html.split("function about()", 1)[1].split("let courseIntroPlayed", 1)[0]
        self.assertIn("Курс предназначен для образовательной практики. Он не заменяет прямую помощь психотерапевта и не ставит диагнозы. Разборы строятся по готовым вариантам ответов и личным ответам непосредственно от автора курса.", about)
        self.assertNotIn("https://www.mheducation.com/highered/mhp/product/crucial-conversations-3e.html", about)
        self.assertNotIn("https://www.cci.health.wa.gov.au/Resources/Looking-After-Yourself/Assertiveness", about)
        self.assertNotIn("https://www.med.upenn.edu/dbt/discover-dbt-interpersonal-effectiveness", about)
        self.assertNotIn("https://www.who.int/publications/i/item/9789240039803", about)

    def test_requires_consent(self):
        self.assertEqual(self.call(consent=False).status_code, 400)
    def test_unknown_case(self):
        self.assertEqual(self.call(case_id="fake").status_code, 400)
    def test_safety_stops_without_external_call(self):
        with patch.object(v2, "model_reply") as model, patch.object(v2.paid, "reserve_turn") as reserve:
            for update in ({"unsafe": True}, {"priority":"Безопасность"}, {"message":"Муж меня бьёт"}, {"case_id":"10-0"}, {"case_id":"10-9"}, {"case_id":"8-1"}):
                res=self.call(**update)
                self.assertEqual(res.status_code, 200)
                self.assertTrue(res.json["safety"])
            model.assert_not_called()
            reserve.assert_not_called()
    def test_no_live_access(self):
        with patch.object(v2, "configured", return_value=False):
            self.assertEqual(self.call().status_code, 503)
        with patch.object(v2, "configured", return_value=True), patch.object(v2, "email_for_request", return_value=None):
            self.assertEqual(self.call().status_code, 401)
    def test_mode_rounds(self):
        for mode in ("partner", "rehearsal"):
            data=v2.validate({**self.base, "mode":mode, "history":[{"user":"Первый ответ","reaction":"Понятно"},{"user":"Второй ответ","reaction":"Хорошо"}]})
            self.assertTrue(data["last"])
        for mode in ("mentor", "review"):
            self.assertTrue(v2.validate({**self.base,"mode":mode})["last"])
    def test_quota_and_refund(self):
        with patch.object(v2, "configured", return_value=True), patch.object(v2, "email_for_request", return_value="test@example.invalid"), patch.object(v2.paid,"rate_allowed",return_value=True), patch.object(v2.paid,"reserve_turn",return_value=(True,"20261129",17)), patch.object(v2.paid,"refund_turn") as refund, patch.object(v2,"model_reply",side_effect=RuntimeError):
            self.assertEqual(self.call().status_code,502)
            refund.assert_called_once_with("test@example.invalid","20261129")
    def test_model_result(self):
        result={k:"Учебный комментарий" for k in v2.KEYS}
        result["safety"]=False
        with patch.object(v2, "configured", return_value=True), patch.object(v2,"email_for_request",return_value="test@example.invalid"), patch.object(v2.paid,"rate_allowed",return_value=True), patch.object(v2.paid,"reserve_turn",return_value=(True,"20261129",17)), patch.object(v2,"model_reply",return_value=result):
            res=self.call()
            self.assertEqual(res.status_code,200)
            self.assertFalse(res.json["done"])
            self.assertEqual(res.json["remaining"],17)
            self.assertTrue(self.call(mode="mentor").json["done"])
    def test_exhausted(self):
        with patch.object(v2,"configured",return_value=True), patch.object(v2,"email_for_request",return_value="test@example.invalid"), patch.object(v2.paid,"rate_allowed",return_value=True), patch.object(v2.paid,"reserve_turn",return_value=(False,None,0)), patch.object(v2,"model_reply") as model:
            self.assertEqual(self.call().status_code,429)
            model.assert_not_called()

if __name__=="__main__":
    unittest.main()
