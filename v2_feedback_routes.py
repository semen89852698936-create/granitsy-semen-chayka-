"""Fail-closed HTTP layer for personal reviews. Disabled by default."""
from __future__ import annotations

import os
import re
import time
from functools import lru_cache, wraps
from urllib.parse import urlsplit
from flask import Blueprint, jsonify, request
from sqlalchemy import create_engine
from werkzeug.security import check_password_hash
from cryptography.fernet import Fernet
import paid_access as paid
from v2_feedback_store import Store, Conflict

bp = Blueprint("individual_feedback", __name__, url_prefix="/api/v2/feedback")
COOKIE = "__Host-granitsy-author"
TTL = 4 * 3600
SOURCE = re.compile(r"(?:case|follow|task):(?:[0-9]|1[01])-[0-9]|dialogue:(?:[0-9]|1[01]):[0-2]|survey:(?:[0-9]|[12][0-9])|map:[0-7]|guide:[0-2]:[0-7]|journal:[0-2]")
ID = re.compile(r"[A-Za-z0-9_-]{16,64}")
URGENT = re.compile(r"хочу (?:умереть|покончить с собой)|убью себя|мне угрожают (?:убить|избить)|боюсь за свою жизнь|меня сейчас (?:бьют|душат)|я в непосредственной опасности", re.I)
SAFETY = ("Если речь о непосредственной угрозе жизни или здоровью, не жди ответа курса. "
          "Обратись в местные экстренные службы, если это безопасно, или к доступной кризисной помощи. "
          "Курс не является экстренной службой.")


def now():
    return int(time.time())


def settings():
    # Separate database, separate keys, deliberate enable, explicit retention and policy.
    if os.getenv("V2_FEEDBACK_ENABLED") != "1":
        return None
    url = os.getenv("V2_FEEDBACK_DATABASE_URL", "")
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    if not url.startswith("postgresql+psycopg://") or not paid.enabled() or not paid.configured():
        return None
    key = os.getenv("V2_FEEDBACK_ENCRYPTION_KEY", "").encode()
    identity = os.getenv("V2_FEEDBACK_IDENTITY_KEY", "").encode()
    password_hash = os.getenv("V2_AUTHOR_PASSWORD_HASH", "")
    policy = os.getenv("V2_FEEDBACK_POLICY_VERSION", "").strip()
    try:
        days = int(os.getenv("V2_FEEDBACK_RETENTION_DAYS", ""))
        Fernet(key)
    except (ValueError, TypeError):
        return None
    if not 1 <= days <= 365 or len(identity) < 32 or not password_hash.startswith("scrypt:") or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", policy):
        return None
    if url == os.getenv("DATABASE_URL", ""):
        return None
    return url, key, identity, password_hash, policy, days*86400


@lru_cache(maxsize=1)
def _store(url, key, identity):
    return Store(create_engine(url, pool_pre_ping=True, pool_recycle=300, hide_parameters=True), key, identity)


def store(cfg):
    return _store(*cfg[:3])


def reply(payload, status=200):
    response = jsonify(payload)
    response.status_code = status
    return response


@bp.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def same_origin():
    try:
        origin = urlsplit(request.headers.get("Origin", ""))
        return (origin.scheme == "https" and origin.netloc == request.host
                and not origin.path and not origin.query and not origin.fragment
                and request.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none"))
    except ValueError:
        return False


def body():
    if not request.is_json or request.content_length is None or request.content_length > 24000:
        raise ValueError("Invalid JSON")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Invalid body")
    return data


def guarded(role):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            cfg = settings()
            if cfg is None:
                return reply({"error": "Индивидуальные разборы пока не подключены."}, 404)
            if request.method not in ("GET", "HEAD") and not same_origin():
                return reply({"error": "Недопустимый источник запроса."}, 403)
            try:
                db = store(cfg)
                ts = now()
                if role == "participant":
                    email = paid.session_email(request.cookies.get(paid.COOKIE_NAME, ""))
                    if not email:
                        return reply({"error": "Войди в оплаченный аккаунт."}, 401)
                    actor = db.owner(email)
                elif role == "author":
                    actor = request.cookies.get(COOKIE, "")
                    if not db.author_valid(actor, ts):
                        return reply({"error": "Требуется вход автора."}, 401)
                else:
                    actor = None
                return fn(db, cfg, ts, actor, *args, **kwargs)
            except Conflict:
                return reply({"error": "Обращение уже изменено или идентификатор использован."}, 409)
            except (ValueError, TypeError):
                return reply({"error": "Проверь данные запроса."}, 400)
            except Exception:
                # Do not log request content, parameters, credentials or sensitive SQL.
                return reply({"error": "Сервис временно недоступен."}, 503)
        return wrapped
    return decorate


@bp.get("/status")
@guarded("participant")
def status(db, cfg, ts, actor):
    return reply({"available": True, "policy_version": cfg[4], "retention_days": cfg[5]//86400,
                  "safety": SAFETY, "external_ai": False})


@bp.post("/requests")
@guarded("participant")
def create(db, cfg, ts, actor):
    d = body()
    if set(d) != {"request_id", "source", "answer", "consent", "policy_version", "urgent"}:
        raise ValueError("Unexpected fields")
    if d["consent"] is not True or d["policy_version"] != cfg[4] or type(d["urgent"]) is not bool:
        raise ValueError("Consent required")
    if not isinstance(d["request_id"], str) or not ID.fullmatch(d["request_id"]):
        raise ValueError("ID")
    if not isinstance(d["source"], str) or not SOURCE.fullmatch(d["source"]):
        raise ValueError("Source")
    answer = d["answer"]
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 4000:
        raise ValueError("Answer")
    if d["urgent"] or URGENT.search(answer):
        return reply({"error": SAFETY, "urgent": True, "submitted": False}, 422)
    if not db.allow("submit", actor, ts, 20, 86400):
        return reply({"error": "Достигнут дневной лимит отправки."}, 429)
    result, created = db.create(actor, d["request_id"], d["source"], answer.strip(), ts, cfg[5], cfg[4], True)
    return reply(result, 201 if created else 200)


@bp.get("/requests")
@guarded("participant")
def listing(db, cfg, ts, actor):
    return reply({"items": db.participant_list(actor, ts)})


@bp.get("/requests/<id>")
@guarded("participant")
def get_request(db, cfg, ts, actor, id):
    result = db.participant(actor, id, ts)
    return reply(result) if result else reply({"error": "Обращение не найдено."}, 404)


@bp.delete("/requests/<id>")
@guarded("participant")
def cancel_request(db, cfg, ts, actor, id):
    if not db.cancel(actor, id, ts):
        return reply({"error": "Обращение не найдено."}, 404)
    return reply({"status": "cancelled"})


@bp.post("/author/login")
@guarded(None)
def author_login(db, cfg, ts, actor):
    if not db.allow("author-login", "global", ts, 10, 600):
        return reply({"error": "Слишком много попыток входа."}, 429)
    d = body()
    secret = d.get("password")
    if set(d) != {"password"} or not isinstance(secret, str) or len(secret) > 512 or not check_password_hash(cfg[3], secret):
        return reply({"error": "Неверные данные входа."}, 401)
    db.author_logout(request.cookies.get(COOKIE, ""))
    token = db.author_session(ts, TTL)
    res = reply({"authenticated": True})
    res.set_cookie(COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="Strict", path="/")
    return res


@bp.post("/author/logout")
@guarded("author")
def author_logout(db, cfg, ts, actor):
    db.author_logout(actor)
    res = reply({"authenticated": False})
    res.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Strict", path="/")
    return res


@bp.get("/author/queue")
@guarded("author")
def queue(db, cfg, ts, actor):
    offset = int(request.args.get("offset", "0"))
    if not 0 <= offset <= 100000:
        raise ValueError("Offset")
    return reply({"items": db.queue(ts, offset)})


@bp.get("/author/requests/<id>")
@guarded("author")
def author_detail(db, cfg, ts, actor, id):
    result = db.author_detail(id, ts)
    return reply(result) if result else reply({"error": "Обращение не найдено."}, 404)


@bp.post("/author/requests/<id>/approve")
@guarded("author")
def author_approve(db, cfg, ts, actor, id):
    d = body()
    if set(d) != {"text", "confirm", "consultation_invited"} or d["confirm"] is not True:
        raise ValueError("Personal confirmation required")
    if not isinstance(d["text"], str) or not d["text"].strip() or len(d["text"]) > 12000:
        raise ValueError("Reply")
    # Consultation availability is not configured in this stage. Never promise a session.
    if d["consultation_invited"] is not False:
        raise ValueError("Consultations not configured")
    result = db.approve(id, ts, d["text"], False, author_verified=True)
    return reply(result) if result else reply({"error": "Обращение не найдено."}, 404)


def purge_expired():
    cfg = settings()
    if cfg is None:
        raise RuntimeError("Feedback not configured")
    store(cfg).purge(now())


if __name__ == "__main__":
    purge_expired()
