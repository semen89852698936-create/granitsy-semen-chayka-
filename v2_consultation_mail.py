"""Free consultation contact requests: email only, no booking calendar or request storage."""
import os
import re
from urllib.parse import urlsplit
from flask import Blueprint, jsonify, request
import paid_access as paid

bp = Blueprint("consultation_mail", __name__)
MESSENGERS = {"telegram":"Telegram","whatsapp":"WhatsApp","max":"MAX","viber":"Viber","other":"Другой мессенджер"}
PHONE = re.compile(r"[+0-9 ()-]{7,32}", re.ASCII)


def config():
    if os.getenv("V2_CONSULTATION_MAIL_ENABLED") != "1":
        return None
    try:
        recipient = paid.normalize_email(os.getenv("V2_CONSULTATION_EMAIL"))
        privacy = urlsplit(os.getenv("V2_CONSULTATION_PRIVACY_URL", ""))
        if privacy.scheme != "https" or not privacy.hostname or privacy.username or privacy.password:
            return None
        if not os.getenv("MAIL_FROM","").strip() or not (os.getenv("RESEND_API_KEY","").strip() or all(os.getenv(k,"").strip() for k in ("SMTP_HOST","SMTP_USER","SMTP_PASS"))):
            return None
        if not os.getenv("DATABASE_URL","").strip() or len(os.getenv("PAID_ACCESS_SECRET","")) < 32:
            return None
        return recipient, privacy.geturl()
    except (ValueError, TypeError):
        return None


def ready():
    return config() is not None


def response(payload, code=200):
    r = jsonify(payload)
    r.status_code = code
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    return r


@bp.get("/api/v2/consultation-mail")
def status():
    cfg = config()
    return response({"available": bool(cfg), "privacy_url": cfg[1] if cfg else None})


@bp.post("/api/v2/consultation-mail")
def submit():
    cfg = config()
    if not cfg:
        return response({"error":"Запись пока не открыта."},503)
    try:
        origin = urlsplit(request.headers.get("Origin",""))
        if origin.scheme != "https" or origin.netloc != request.host or origin.path or origin.query or origin.fragment or request.headers.get("Sec-Fetch-Site","same-origin") not in ("same-origin","none"):
            return response({"error":"Недопустимый источник запроса."},403)
        if not request.is_json or request.content_length is None or request.content_length > 16384:
            return response({"error":"Проверьте данные заявки."},400)
        data = request.get_json(silent=True)
        if not isinstance(data,dict) or set(data) != {"first_name","last_name","phone","messenger","reason","consent"} or data["consent"] is not True:
            return response({"error":"Проверьте данные заявки и согласие."},400)
        first_name, last_name = data["first_name"], data["last_name"]
        if any(not isinstance(n,str) or not n.strip() or len(n)>80 or any(ord(c)<32 or ord(c)==127 for c in n) for n in (first_name,last_name)):
            return response({"error":"Укажите имя и фамилию."},400)
        phone = data["phone"]
        messenger = data["messenger"]
        reason = data["reason"]
        if not isinstance(reason,str) or not reason.strip() or len(reason) > 1000 or "\x00" in reason:
            return response({"error":"Укажите причину обращения (до 1000 символов)."},400)
        if not isinstance(phone,str) or not PHONE.fullmatch(phone.strip()) or not 7 <= sum(c.isdigit() for c in phone) <= 15 or not isinstance(messenger,str) or messenger not in MESSENGERS:
            return response({"error":"Укажите номер телефона и мессенджер."},400)
        if paid.enabled() and not paid.session_email(request.cookies.get(paid.COOKIE_NAME,"")):
            return response({"error":"Войдите в свой аккаунт."},401)
        ip = (request.headers.get("x-forwarded-for") or request.remote_addr or "unknown").split(",")[0].strip()
        if not paid.rate_allowed(ip,"consultation-mail",3,3600) or not paid.rate_allowed("global","consultation-mail-global",30,3600):
            return response({"error":"Слишком много заявок. Попробуйте позже."},429)
        paid.send_email(cfg[0],"Заявка на бесплатную онлайн-консультацию",
                        "Имя: "+first_name.strip()+"\nФамилия: "+last_name.strip()+"\nТелефон: "+phone.strip()+"\nПредпочтительный мессенджер: "+MESSENGERS[messenger]+"\n\nПричина обращения:\n"+reason.strip())
        return response({"sent":True})
    except Exception:
        # Never log submitted contact details or SMTP credentials.
        return response({"error":"Не удалось отправить заявку. Попробуйте позже."},503)
