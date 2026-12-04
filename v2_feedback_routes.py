"""Fail-closed HTTP layer for personal reviews. Disabled by default."""
from __future__ import annotations

import os
import re
import time
from functools import lru_cache, wraps
from urllib.parse import urlsplit
from flask import Blueprint, jsonify, request
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from pathlib import Path
from flask import send_file, redirect
from werkzeug.security import check_password_hash
from cryptography.fernet import Fernet
import paid_access as paid
from v2_feedback_store import Store, Conflict, Limit
import v2_feedback_ai as review_ai
from v2_consultation import Consultations
from v2_consultation_mail import ready as consultation_mail_ready
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

bp = Blueprint("individual_feedback", __name__, url_prefix="/api/v2/feedback")
ui = Blueprint("individual_feedback_ui", __name__)
ROOT = Path(__file__).resolve().parent / "v2"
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
    try:
        separate, payment = make_url(url), make_url(os.environ["DATABASE_URL"])
        if (separate.host, separate.port or 5432, separate.database) == (payment.host, payment.port or 5432, payment.database):
            return None
        privacy = urlsplit(os.getenv("V2_FEEDBACK_PRIVACY_URL", ""))
        if privacy.scheme != "https" or not privacy.hostname or privacy.username or privacy.password:
            return None
    except (ValueError, KeyError, ArgumentError):
        return None
    return url, key, identity, password_hash, policy, days*86400


@lru_cache(maxsize=1)
def _store(url, key, identity):
    return Store(create_engine(url, pool_pre_ping=True, pool_recycle=300, hide_parameters=True), key, identity)


def store(cfg):
    return _store(*cfg[:3])


def review_mail_ready():
    return (os.getenv("V2_REVIEW_MAIL_ENABLED") == "1"
            and os.getenv("VERCEL") != "1"
            and bool(os.getenv("MAIL_FROM", "").strip())
            and bool(os.getenv("RESEND_API_KEY", "").strip()
                     or all(os.getenv(k, "").strip() for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"))))


def consultation_settings():
    # Legacy calendar prototype retired by the author. Never enable it.
    return None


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
                    if not db.author_valid(actor, ts, cfg[3]):
                        return reply({"error": "Требуется вход автора."}, 401)
                else:
                    actor = None
                return fn(db, cfg, ts, actor, *args, **kwargs)
            except Limit:
                return reply({"error": "Авторские разборы исчерпаны или пакет ещё не подтверждён."}, 409)
            except Conflict:
                return reply({"error": "Обращение уже изменено или идентификатор использован."}, 409)
            except (ValueError, TypeError):
                return reply({"error": "Проверь данные запроса."}, 400)
            except Exception:
                # Do not log request content, parameters, credentials or sensitive SQL.
                return reply({"error": "Сервис временно недоступен."}, 503)
        return wrapped
    return decorate


def quota_enabled():
    return os.getenv("V2_REVIEW_QUOTA_ENABLED") == "1"


def participant_quota(db, actor):
    # Idempotent lazy grant from the separate trusted payment database.
    q = db.review_quota(actor)
    if q["initialized"]:
        return q
    email = paid.session_email(request.cookies.get(paid.COOKIE_NAME, ""))
    if not email or db.owner(email) != actor:
        return q
    order = paid.verified_review_order(email)
    return db.grant_initial_review_quota(actor, *order) if order else q


@bp.get("/status")
@guarded("participant")
def status(db, cfg, ts, actor):
    return reply({"available": True, "consultations": consultation_mail_ready(), "policy_version": cfg[4], "retention_days": cfg[5]//86400,
                  "privacy_url": os.getenv("V2_FEEDBACK_PRIVACY_URL", ""), "safety": SAFETY, "external_ai": review_ai.ready(), "review_mail": review_mail_ready(), "review_quota": participant_quota(db, actor) if quota_enabled() else None})


@bp.post("/requests")
@guarded("participant")
def create(db, cfg, ts, actor):
    d = body()
    required = {"request_id", "source", "answer", "consent", "policy_version", "urgent"}
    if not required <= set(d) or set(d) - required - {"ai_consent"}:
        raise ValueError("Unexpected fields")
    ai_consent = d.get("ai_consent", False)
    if type(ai_consent) is not bool or (ai_consent and not review_ai.ready()):
        raise ValueError("AI consent or service unavailable")
    if d["consent"] is not True or d["policy_version"] != cfg[4] or type(d["urgent"]) is not bool:
        raise ValueError("Consent required")
    if not isinstance(d["request_id"], str) or not ID.fullmatch(d["request_id"]):
        raise ValueError("ID")
    if not isinstance(d["source"], str) or d["source"] not in source_catalog():
        raise ValueError("Source")
    answer = d["answer"]
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 4000:
        raise ValueError("Answer")
    if d["urgent"] or URGENT.search(answer):
        return reply({"error": SAFETY, "urgent": True, "submitted": False}, 422)
    if not db.allow("submit", actor, ts, 20, 86400):
        return reply({"error": "Достигнут дневной лимит отправки."}, 429)
    email = paid.session_email(request.cookies.get(paid.COOKIE_NAME, "")) if review_mail_ready() else None
    if review_mail_ready() and not email:
        return reply({"error": "Войди в свой аккаунт."}, 401)
    enforce = quota_enabled()
    if enforce:
        participant_quota(db, actor)
    result, created = db.create(actor, d["request_id"], d["source"], answer.strip(), ts, cfg[5], cfg[4], True, ai_consent=ai_consent, email=email, enforce_review_quota=enforce)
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
    db.author_logout(request.cookies.get(COOKIE, ""), cfg[3])
    token = db.author_session(ts, TTL, cfg[3])
    res = reply({"authenticated": True})
    res.set_cookie(COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="Strict", path="/")
    return res


@bp.post("/author/logout")
@guarded("author")
def author_logout(db, cfg, ts, actor):
    db.author_logout(actor, cfg[3])
    res = reply({"authenticated": False})
    res.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Strict", path="/")
    return res


@bp.get("/author/queue")
@guarded("author")
def queue(db, cfg, ts, actor):
    offset = int(request.args.get("offset", "0"))
    if not 0 <= offset <= 100000:
        raise ValueError("Offset")
    return reply({"items": db.queue(ts, offset), "consultations": consultation_mail_ready()})


@bp.get("/author/requests/<id>")
@guarded("author")
def author_detail(db, cfg, ts, actor, id):
    result = db.author_detail(id, ts)
    if result:
        result["source_context"] = source_catalog().get(result["payload"]["source"], {})
        result["ai_draft_available"] = bool(review_ai.ready() and result["payload"].get("ai_consent") is True and result["policy"] == cfg[4] and not result["approved"])
    return reply(result) if result else reply({"error": "Обращение не найдено."}, 404)


@bp.post("/author/requests/<id>/draft")
@guarded("author")
def author_draft(db, cfg, ts, actor, id):
    if body() != {}:
        raise ValueError("Unexpected fields")
    if not review_ai.ready():
        return reply({"error": "Подготовка черновика ИИ пока не подключена."}, 503)
    result = db.author_detail(id, ts)
    if not result:
        return reply({"error": "Обращение не найдено."}, 404)
    if result["approved"] or result["policy"] != cfg[4] or result["payload"].get("ai_consent") is not True:
        return reply({"error": "Нет действующего согласия на обработку ИИ или ответ уже одобрен."}, 409)
    context = source_catalog().get(result["payload"]["source"])
    if not context:
        return reply({"error": "Исходный вопрос не найден."}, 409)
    if not db.allow("ai-draft", "global", ts, 20, 86400):
        return reply({"error": "Достигнут дневной лимит черновиков."}, 429)
    try:
        text = review_ai.draft(context, result["payload"]["answer"])
    except Exception:
        return reply({"error": "Не удалось подготовить черновик. Можно написать разбор вручную."}, 503)
    latest = db.author_detail(id, now())
    if not latest or latest["approved"]:
        return reply({"error": "Обращение изменилось или удалено."}, 409)
    return reply({"draft": text})


@bp.post("/author/requests/<id>/approve")
@guarded("author")
def author_approve(db, cfg, ts, actor, id):
    d = body()
    if set(d) != {"text", "confirm", "consultation_invited"} or d["confirm"] is not True:
        raise ValueError("Personal confirmation required")
    if not isinstance(d["text"], str) or not d["text"].strip() or len(d["text"]) > 12000:
        raise ValueError("Reply")
    # Consultation availability is not configured in this stage. Never promise a session.
    if type(d["consultation_invited"]) is not bool or (d["consultation_invited"] and not consultation_mail_ready()):
        raise ValueError("Consultations not configured")
    result = db.approve(id, ts, d["text"], d["consultation_invited"], author_verified=True)
    return reply(result) if result else reply({"error": "Обращение не найдено."}, 404)


@lru_cache(maxsize=1)
def source_catalog():
    import json
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    main = json.JSONDecoder().raw_decode(html.split("const data=", 1)[1])[0]
    dialogues = json.JSONDecoder().raw_decode(html.split("const chapterDialogues=", 1)[1])[0]
    result = {}
    for i, ch in enumerate(main["chapters"]):
        for j, c in enumerate(ch["cases"]):
            result[f"case:{i}-{j}"] = {"title": c["title"], "question": "Как можно отреагировать?", "context": c["scene"]}
            result[f"follow:{i}-{j}"] = {"title": c["title"], "question": c["followUp"]["question"], "context": c["scene"]}
        for j, t in enumerate(ch["tasks"]):
            result[f"task:{i}-{j}"] = {"title": t["title"], "question": t["result"]["question"]}
        for j, q in enumerate(dialogues[i]["questions"]):
            result[f"dialogue:{i}:{j}"] = {"title": ch["title"], "question": q["q"]}
    for i, question in enumerate(main["questions"]):
        result[f"survey:{i}"] = {"title": "Мой портрет", "question": question}
    decoder = json.JSONDecoder()
    map_questions = decoder.raw_decode(html.split("const mapQuestions=", 1)[1])[0]
    map_fields = decoder.raw_decode(html.split("const mapFields=", 1)[1])[0]
    for i, q in enumerate(map_questions):
        result[f"map:{i}"] = {"title": "Карта сценария", "question": q["q"]}
    # Use stable field IDs shared with the UI; deleting a field must not shift later sources.
    map_field_ids = decoder.raw_decode(html.split("const mapFieldIds=", 1)[1])[0]
    if (len(map_field_ids) != len(map_fields) or
            any(type(i) is not int or i < 0 for i in map_field_ids) or
            len(set(map_field_ids)) != len(map_field_ids)):
        raise ValueError("Map source mapping")
    for i, f in zip(map_field_ids, map_fields):
        result[f"map-field:{i}"] = {"title": "Карта сценария", "question": f[0], "context": f[1]}
    client = (ROOT / "client.js").read_text(encoding="utf-8")
    # Simulator feedback covers a single explicit reply, not the conversation transcript.
    # Include the exact scripted preceding statement in the validated source context.
    scenarios = decoder.raw_decode(client.split("const scenarios=", 1)[1])[0]
    for scenario in scenarios:
        i, j = (int(x) for x in scenario["id"].split("-"))
        case = main["chapters"][i]["cases"][j]
        for n in range(3):
            previous_choices = ("start",) if n == 0 else range(-1, 5)
            for previous in previous_choices:
                if n == 0:
                    reaction = scenario["opening"]
                elif previous == -1:
                    reaction = scenario["own"][n - 1]
                else:
                    reaction = scenario["rounds"][n - 1][previous][1]
                result[f"sim:{scenario['id']}:{n}:{previous}"] = {
                    "title": case["title"],
                    "question": f"Реплика собеседника (раунд {n + 1}): {reaction}",
                    "context": case["scene"],
                }
    guide_reviews = decoder.raw_decode(client.split("const guideReviews=", 1)[1])[0]
    # The guide declaration is JS object syntax; each fields array itself is JSON.
    guide_fields = [decoder.raw_decode(x)[0] for x in re.findall(r"fields:\s*(\[.*?\])(?=\})", client.split("const followChoices=", 1)[0], re.S)]
    guide_titles = ("Разбор своей ситуации","Репетиция разговора","Разбор состоявшегося разговора")
    if len(guide_fields) != 3:
        raise ValueError("Guide source mapping")
    for i, title in enumerate(guide_titles):
        for j, q in enumerate(guide_reviews[i]):
            result[f"guide:{i}:{j}"] = {"title": title, "question": q["q"]}
        for j, f in enumerate(guide_fields[i]):
            result[f"guide-field:{i}:{j}"] = {"title": title, "question": f[0], "context": f[1]}
    return result


@bp.get("/sources")
@guarded("participant")
def sources(db, cfg, ts, actor):
    return reply({"items": [{"id": k, "title": v["title"], "question": v["question"]}
                            for k, v in source_catalog().items()]})


@ui.after_request
def ui_headers(response):
    no_cache(response)
    response.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    return response


@ui.get("/v2/author")
def author_page():
    if settings() is None:
        return reply({"error": "Недоступно."}, 404)
    return send_file(ROOT / "feedback-author.html", mimetype="text/html")


@ui.get("/v2/feedback")
def participant_page():
    if settings() is None:
        return reply({"error": "Недоступно."}, 404)
    try:
        if not paid.session_email(request.cookies.get(paid.COOKIE_NAME, "")):
            return redirect("/")
    except Exception:
        return reply({"error": "Проверка доступа временно недоступна."}, 503)
    return send_file(ROOT / "feedback-participant.html", mimetype="text/html")


@ui.get("/v2/feedback-assets/<name>")
def asset(name):
    if settings() is None:
        return reply({"error": "Недоступно."}, 404)
    types = {"feedback.js": "application/javascript", "feedback.css": "text/css",
             "feedback-entry.js": "application/javascript", "consultation.js": "application/javascript"}
    if name not in types:
        return reply({"error": "Недоступно."}, 404)
    return send_file(ROOT / name, mimetype=types[name])


def consultation_guard(role):
    def decorate(fn):
        @guarded(role)
        @wraps(fn)
        def wrapped(db, cfg, ts, actor, *args, **kwargs):
            settings = consultation_settings()
            if settings is None:
                return reply({"error": "Запись на консультацию пока не подключена."}, 404)
            return fn(Consultations(db), settings, ts, actor, *args, **kwargs)
        return wrapped
    return decorate


@bp.get("/consultations/status")
@consultation_guard("participant")
def consultation_status(db, cfg, ts, actor):
    return reply({"policy_version": cfg[2], "retention_days": cfg[0]//86400,
                  "duration_minutes": cfg[1], "privacy_url": cfg[3]})


@bp.post("/consultations")
@consultation_guard("participant")
def consultation_create(db, cfg, ts, actor):
    d = body()
    if set(d) != {"request_id","timezone","slots","consent","policy_version"} or d["consent"] is not True or d["policy_version"] != cfg[2]:
        raise ValueError("Consent and allowed fields")
    if not isinstance(d["request_id"], str) or not ID.fullmatch(d["request_id"]):
        raise ValueError("ID")
    zone = d["timezone"]
    if not isinstance(zone,str) or len(zone)>80:
        raise ValueError("Timezone")
    try:
        ZoneInfo(zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Timezone")
    slots=d["slots"]
    if not isinstance(slots,list) or not 1<=len(slots)<=3 or any(type(x) is not int or not ts < x < ts+cfg[0]-cfg[1]*60 for x in slots) or len(set(slots))!=len(slots):
        raise ValueError("Slots")
    if not db.store.allow("consultation-submit", actor, ts, 3, 86400):
        return reply({"error": "Достигнут дневной лимит заявок."},429)
    result, created=db.create(actor,d["request_id"],zone,sorted(slots),ts,*cfg[:1],cfg[2],cfg[1])
    return reply(result,201 if created else 200)


@bp.get("/consultations")
@consultation_guard("participant")
def consultation_list(db,cfg,ts,actor):
    return reply({"items":db.list(ts,owner=actor)})


@bp.get("/consultations/<id>")
@consultation_guard("participant")
def consultation_get(db,cfg,ts,actor,id):
    result=db.get(id,ts,owner=actor)
    return reply(result) if result else reply({"error":"Заявка не найдена."},404)


@bp.post("/consultations/<id>/respond")
@consultation_guard("participant")
def consultation_respond(db,cfg,ts,actor,id):
    d=body()
    if set(d)!={"action","slot"} or d["action"] not in ("accept","decline") or type(d["slot"]) is not int:
        raise ValueError("Response")
    result=db.change(id,ts,d["action"],owner=actor,slot=d["slot"])
    return reply(result) if result else reply({"error":"Заявка не найдена."},404)


@bp.delete("/consultations/<id>")
@consultation_guard("participant")
def consultation_cancel(db,cfg,ts,actor,id):
    result=db.change(id,ts,"cancel",owner=actor)
    return reply(result) if result else reply({"error":"Заявка не найдена."},404)


@bp.get("/author/consultations")
@consultation_guard("author")
def author_consultations(db,cfg,ts,actor):
    offset=int(request.args.get("offset","0"))
    if not 0<=offset<=100000:
        raise ValueError("Offset")
    return reply({"items":db.list(ts,offset=offset)})


@bp.get("/author/consultations/<id>")
@consultation_guard("author")
def author_consultation_detail(db,cfg,ts,actor,id):
    result=db.get(id,ts)
    return reply(result) if result else reply({"error":"Заявка не найдена."},404)


@bp.post("/author/consultations/<id>")
@consultation_guard("author")
def author_consultation_change(db,cfg,ts,actor,id):
    d=body()
    if set(d)!={"action","slot","confirm"} or d["confirm"] is not True or d["action"] not in ("propose","confirm","cancel") or (d["action"]!="cancel" and type(d["slot"]) is not int):
        raise ValueError("Action")
    result=db.change(id,ts,d["action"],slot=d["slot"])
    return reply(result) if result else reply({"error":"Заявка не найдена."},404)


@ui.get("/v2/consultation")
def consultation_page():
    return redirect("/v2#consultation")


@ui.get("/v2/author/consultations")
def author_consultation_page():
    if settings() is None or consultation_settings() is None:
        return reply({"error":"Недоступно."},404)
    return send_file(ROOT/"consultation-author.html",mimetype="text/html")


def purge_expired():
    cfg = settings()
    if cfg is None:
        raise RuntimeError("Feedback not configured")
    db=store(cfg)
    ts=now()
    db.purge(ts)
    Consultations(db).purge(ts)


if __name__ == "__main__":
    purge_expired()
