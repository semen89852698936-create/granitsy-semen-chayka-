"""Consultation pages with synthetic intercepted API, desktop and mobile."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]/"v2"
BASE="https://consultation.test"
ID="synthetic-consultation-id"


def run():
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height in ((1440,900),(390,844)):
            ctx=browser.new_context(viewport={"width":width,"height":height},timezone_id="UTC")
            page=ctx.new_page()
            errors,posts=[],[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            state={"created":False,"status":"pending","slots":[],"proposed_at":None}
            def view():
                return {"id":ID,"submitted_at":100000,"expires_at":9999999999,"duration_minutes":30,
                        "status":state["status"],"slots":state["slots"],"proposed_at":state["proposed_at"]}
            def handler(route):
                req=route.request;path=req.url.split(BASE,1)[-1].split("?",1)[0]
                if not req.url.startswith(BASE+"/"):route.abort();return
                files={"/v2/consultation":"consultation.html","/v2/author/consultations":"consultation-author.html",
                       "/v2/feedback-assets/consultation.js":"consultation.js","/v2/feedback-assets/feedback.css":"feedback.css"}
                if path in files:
                    name=files[path];mime="text/html" if name.endswith(".html") else "application/javascript" if name.endswith(".js") else "text/css"
                    route.fulfill(status=200,content_type=mime,body=(ROOT/name).read_text());return
                prefix="/api/v2/feedback"
                if not path.startswith(prefix):route.fulfill(status=404,body="");return
                path=path[len(prefix):];code=200;data={}
                d=req.post_data_json if req.post_data else None
                if req.method in ("POST","DELETE"):posts.append((path,d))
                if path=="/consultations/status":data={"policy_version":"test","retention_days":30,"duration_minutes":30,"privacy_url":BASE+"/privacy"}
                elif path=="/consultations" and req.method=="POST":
                    state["created"]=True;state["slots"]=d["slots"];data=view();code=201
                elif path in ("/consultations","/author/consultations"):data={"items":[view()] if state["created"] else []}
                elif path=="/consultations/"+ID and req.method=="DELETE":
                    state["status"]="cancelled";data=view()
                elif path=="/consultations/"+ID+"/respond":
                    state["status"]="accepted" if d["action"]=="accept" else "pending";data=view()
                elif path=="/author/consultations/"+ID and req.method=="POST":
                    if d["action"]=="propose":state["status"]="proposed";state["proposed_at"]=d["slot"]
                    elif d["action"]=="confirm":state["status"]="confirmed"
                    else:state["status"]="cancelled"
                    data=view()
                elif path in ("/consultations/"+ID,"/author/consultations/"+ID):data=view()
                else:code=404;data={"error":"Не найдено"}
                route.fulfill(status=code,content_type="application/json",body=json.dumps(data,ensure_ascii=False))
            ctx.route("**/*",handler)
            page.goto(BASE+"/v2/consultation")
            expect(page.locator("#send")).to_be_enabled()
            expect(page.locator("#form")).to_contain_text("Консультация длится 30 минут, в удобное для вас время, бесплатно.")
            slot=page.evaluate("new Date(Date.now()+86400000).toISOString().slice(0,16)")
            page.locator("#slot1").fill(slot)
            page.locator("#send").click()
            assert not posts
            page.locator("#consent").check();page.locator("#send").click()
            expect(page.locator("#info")).to_contain_text("Ожидает согласования")
            assert set(posts[-1][1])=={"request_id","timezone","slots","consent","policy_version"}
            page.goto(BASE+"/v2/author/consultations")
            page.locator("#queue button").click()
            page.locator("#proposal").fill(slot)
            page.locator("#propose").click()
            expect(page.locator("#info")).to_contain_text("Предложено время")
            page.goto(BASE+"/v2/consultation")
            page.locator("#queue button").click();page.locator("#accept").click()
            expect(page.locator("#info")).to_contain_text("ожидается подтверждение автора")
            page.goto(BASE+"/v2/author/consultations")
            page.locator("#queue button").click()
            page.on("dialog",lambda d:d.accept())
            page.locator("#confirm").click()
            expect(page.locator("#info")).to_contain_text("Время согласовано автором")
            page.goto(BASE+"/v2/consultation")
            page.locator("#queue button").click()
            expect(page.locator("#info")).to_contain_text("Время согласовано автором")
            page.locator("#cancel").click()
            expect(page.locator("#queue")).to_contain_text("Отменено")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
            assert not errors,errors
            ctx.close()
        browser.close()
    print("PASS: consultation request, proposal, acceptance, confirmation and cancellation UI")


if __name__=="__main__":
    run()
