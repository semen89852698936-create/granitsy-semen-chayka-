"""Synthetic UI flow with intercepted API: backend authorization is tested separately."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1] / "v2"
BASE = "https://feedback.test"
ID = "synthetic-queue-id"
DATA = {"id": ID, "source":"follow:0-0", "submitted_at":100000, "expires_at":300000, "status":"pending"}


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in ((1440,900),(390,844)):
            ctx = browser.new_context(viewport={"width":width,"height":height})
            page = ctx.new_page()
            errors, posts = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            state = {"sent":False,"logged":False,"approved":False}
            def handler(route):
                req=route.request
                path=req.url.split(BASE,1)[-1].split("?",1)[0]
                if not req.url.startswith(BASE+"/"):
                    route.abort(); return
                files={"/v2/feedback":"feedback-participant.html","/v2/author":"feedback-author.html",
                       "/v2/feedback-assets/feedback.js":"feedback.js","/v2/feedback-assets/feedback.css":"feedback.css"}
                if path in files:
                    name=files[path]
                    mime="text/html" if name.endswith(".html") else "application/javascript" if name.endswith(".js") else "text/css"
                    route.fulfill(status=200,content_type=mime,body=(ROOT/name).read_text());return
                prefix="/api/v2/feedback"
                if not path.startswith(prefix): route.fulfill(status=404,body="");return
                path=path[len(prefix):]; code=200; data={}
                if req.method in ("POST","DELETE"): posts.append((path,req.post_data_json if req.post_data else None))
                if path=="/status":
                    data={"policy_version":"test","retention_days":30,"safety":"Учебная форма не для срочной помощи.","privacy_url":"https://feedback.test/privacy","external_ai":True}
                elif path=="/sources": data={"items":[{"id":"follow:0-0","title":"Ситуация","question":"Следующий шаг?"}]}
                elif path=="/requests" and req.method=="POST":
                    state["sent"]=True;data=DATA;code=201
                elif path=="/requests": data={"items":[DATA] if state["sent"] else []}
                elif path=="/requests/"+ID and req.method=="DELETE":
                    state["sent"]=False;data={"status":"cancelled"}
                elif path=="/requests/"+ID:
                    data={**DATA,"answer":"Синтетический ответ"}
                    if state["approved"]: data.update(status="available",text="Проверенный ответ",signature="Отвечает автор курса Семён Чайка")
                elif path=="/author/login": state["logged"]=True;data={"authenticated":True}
                elif path=="/author/logout": state["logged"]=False;data={"authenticated":False}
                elif path=="/author/queue":
                    if not state["logged"]: code=401;data={"error":"Требуется вход автора."}
                    else: data={"items":[DATA] if not state["approved"] else []}
                elif path=="/author/requests/"+ID:
                    data={"id":ID,"payload":{"source":"follow:0-0","answer":"Синтетический ответ"},"source_context":{"title":"Ситуация","question":"Следующий шаг?"},"approved":False,"ai_draft_available":True}
                elif path=="/author/requests/"+ID+"/draft": data={"draft":"Учебный черновик ИИ"}
                elif path=="/author/requests/"+ID+"/approve": state["approved"]=True;data={"id":ID}
                else: code=404;data={"error":"Не найдено"}
                route.fulfill(status=code,content_type="application/json",body=json.dumps(data,ensure_ascii=False))
            ctx.route("**/*",handler)
            page.goto(BASE+"/v2/feedback?source=follow:0-0")
            expect(page.locator("#send")).to_be_enabled()
            page.locator("#answer").fill("Синтетический ответ")
            page.locator("#send").click()
            assert not posts, posts
            page.locator("#consent").check()
            page.locator("#ai-consent").check()
            page.locator("#send").click()
            expect(page.locator("#submitted")).to_have_text("Синтетический ответ")
            assert posts[-1][1]["consent"] is True
            assert posts[-1][1]["ai_consent"] is True
            expect(page.locator("#signature")).to_be_empty()
            page.goto(BASE+"/v2/author")
            page.locator("#password").fill("synthetic")
            page.locator("#login-form button").click()
            expect(page.locator("#cabinet")).to_be_visible()
            page.locator("#queue button").click()
            expect(page.locator("#answer")).to_have_text("Синтетический ответ")
            page.locator("#generate-draft").click()
            expect(page.locator("#reply")).to_have_value("Учебный черновик ИИ")
            assert not state["approved"]
            page.locator("#reply").fill("Проверенный ответ")
            page.locator("#approve").click()
            assert not state["approved"]
            page.locator("#confirm").check()
            page.locator("#approve").click()
            expect(page.locator("#status")).to_contain_text("Ответ одобрен")
            assert state["approved"]
            page.locator("#logout").click()
            expect(page.locator("#login")).to_be_visible()
            page.goto(BASE+"/v2/feedback")
            page.locator("#queue button").click()
            expect(page.locator("#signature")).to_have_text("Отвечает автор курса Семён Чайка")
            page.on("dialog",lambda d:d.accept())
            page.locator("#cancel").click()
            expect(page.locator("#queue")).to_have_text("Пока нет обращений.")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
            assert not errors, errors
            ctx.close()
        browser.close()
    print("PASS: participant consent, author approval, release and deletion UI on desktop/mobile")


if __name__=="__main__":
    run()
