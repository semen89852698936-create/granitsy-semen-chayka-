"""Owner-only V2 evaluation on a single Timeweb Docker stand.

Independent of paid access. Never use this as a public or commercial quota.
Counter is shared by Gunicorn workers in one container, resets on replacement.
"""
import hashlib
import hmac
import os
import sqlite3
import time
from contextlib import closing
from urllib.parse import urlsplit

from flask import request, redirect, Response

COOKIE = "granitsy_v2_owner"
LIMIT = 18
TTL = 4 * 3600

def enabled():
    return (
        os.getenv("V2_OWNER_TEST_ENABLED") == "1"
        and os.getenv("PAYWALL_ENABLED", "").lower() not in ("1", "true", "yes")
        and len(os.getenv("V2_OWNER_TEST_SECRET", "")) >= 32
        and bool(os.getenv("YANDEX_API_KEY", "").strip())
        and bool(os.getenv("YANDEX_FOLDER_ID", "").strip())
        and os.getenv("VERCEL", "") != "1"
    )

def _sign(value):
    return hmac.new(os.environ["V2_OWNER_TEST_SECRET"].encode(), value.encode(), hashlib.sha256).hexdigest()

def token():
    exp = str(int(time.time()) + TTL)
    return exp + "." + _sign(exp)

def authorized():
    if not enabled():
        return False
    try:
        exp, sig = request.cookies.get(COOKIE, "").split(".", 1)
        now = int(time.time())
        return now < int(exp) <= now + TTL and hmac.compare_digest(_sign(exp), sig)
    except (ValueError, TypeError):
        return False

def _db():
    db = sqlite3.connect(os.getenv("V2_OWNER_TEST_DB", "/tmp/granitsy-v2-owner-quota.sqlite3"), timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY CHECK(id=1), used INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO budget (id, used) VALUES (1,0)")
    db.commit()
    return db

def remaining():
    with closing(_db()) as db:
        return max(0, LIMIT - db.execute("SELECT used FROM budget WHERE id=1").fetchone()[0])

def reserve():
    with closing(_db()) as db:
        db.execute("BEGIN IMMEDIATE")
        used = db.execute("SELECT used FROM budget WHERE id=1").fetchone()[0]
        if used >= LIMIT:
            db.rollback()
            return False, 0
        db.execute("UPDATE budget SET used=used+1 WHERE id=1")
        db.commit()
        return True, LIMIT-used-1

def login(expected_origin=None):
    if not enabled():
        return Response("Недоступно", status=404)
    if request.method == "POST":
        origin = request.headers.get("Origin", "")
        origin_ok = (origin == expected_origin if expected_origin is not None
                     else bool(origin and urlsplit(origin).netloc == request.host))
        if (not origin_ok
            or request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none")):
            return Response("Недопустимый источник запроса.", status=403)
        supplied = request.form.get("secret", "")
        if len(supplied) <= 512 and hmac.compare_digest(supplied.encode(), os.environ["V2_OWNER_TEST_SECRET"].encode()):
            res = redirect("/v2")
            res.set_cookie(COOKIE, token(), max_age=TTL, secure=True, httponly=True, samesite="Strict", path="/")
            res.headers["Cache-Control"] = "no-store"
            return res
        message = "Пароль не совпал."
    else:
        message = ""
    res = Response("""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>МОИ ГРАНИЦЫ · закрытый тест</title><body style="font:16px/1.6 system-ui;background:#f7f4ed;color:#323843;max-width:540px;margin:12vh auto;padding:24px"><h1>Закрытый тест ИИ</h1><p>Доступ только владельцу проекта. Не вводи ключ Yandex: используй отдельный пароль тестового стенда.</p><form method="post"><label>Пароль стенда<br><input type="password" name="secret" required maxlength="512" autocomplete="current-password" style="width:100%;padding:12px;box-sizing:border-box"></label><p>""" + message + """</p><button type="submit" style="padding:12px 24px;background:#323843;color:white;border:0">Войти</button></form><p>18 тестовых обращений на контейнер; не для публичного запуска.</p></body></html>""", mimetype="text/html")
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Robots-Tag"] = "noindex, nofollow"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res
