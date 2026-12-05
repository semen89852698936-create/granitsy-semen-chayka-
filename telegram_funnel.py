"""Disabled-by-default Telegram sales entry; no payment or personal-answer processing."""
import hmac
import json
import os
import re
from urllib.request import Request, urlopen

from flask import Blueprint, request

bp = Blueprint("telegram_funnel", __name__)
CHANNEL = "@chayka_online"
JOIN = "https://t.me/chayka_online"
CHECK = "check_subscription"
WELCOME = "Привет! Это Семён Чайка. Приглашаю тебя в мой авторский канал «Чайка на связи». Подпишись, чтобы познакомиться с курсом."
OFFER = ("Быть собой. И оставаться с другими.\n\n"
         "Как говорить о том, что важно для тебя, не разрушая отношения с теми, кто тебе дорог.\n\n"
         "12 авторских глав, 120 жизненных ситуаций, 600 комментариев к ответам, "
         "120 практических упражнений, 30 вопросов самонаблюдения и тренажёр общения.\n\n"
         "20 индивидуальных разборов, автоматически подготовленных с помощью ИИ по авторской методике. "
         "Бесплатная личная консультация автора (30 минут).\n\n"
         "990 ₽. Один платёж. Бессрочный доступ.\n"
         "Дополнительные разборы после исчерпания: 10 за 490 ₽, 20 за 890 ₽, 30 за 1290 ₽.\n\n"
         "Приём оплаты пока не открыт.")
KEYBOARD = {"inline_keyboard": [[{"text": "Подписаться на канал", "url": JOIN}],
                               [{"text": "Проверить подписку", "callback_data": CHECK}]]}


def telegram_call(token, method, payload):
    req = Request("https://api.telegram.org/bot" + token + "/" + method,
                  data=json.dumps(payload).encode("utf-8"),
                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=8) as response:
            result = json.load(response)
        if not result.get("ok"):
            raise ValueError("telegram failure")
        return result["result"]
    except Exception:
        # Never propagate URLs containing credentials to logs or responses.
        raise RuntimeError("Telegram API unavailable") from None


def is_member(member):
    return member.get("status") in {"creator", "administrator", "member"} or (
        member.get("status") == "restricted" and member.get("is_member") is True)


def handle_update(update, call):
    message = update.get("message")
    if isinstance(message, dict):
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        if chat.get("type") != "private" or chat.get("id") != sender.get("id") or not isinstance(chat.get("id"), int):
            return
        command = (message.get("text") or "").split()
        if command and command[0] == "/start":
            call("sendMessage", {"chat_id": chat["id"], "text": WELCOME, "reply_markup": KEYBOARD})
        return
    query = update.get("callback_query")
    if not isinstance(query, dict) or query.get("data") != CHECK:
        return
    chat = (query.get("message") or {}).get("chat") or {}
    sender = query.get("from") or {}
    user = sender.get("id")
    if chat.get("type") != "private" or not isinstance(user, int) or chat.get("id") != user:
        return
    try:
        membership = call("getChatMember", {"chat_id": CHANNEL, "user_id": user})
        allowed = is_member(membership)
    except (RuntimeError, ValueError, TypeError, AttributeError):
        call("answerCallbackQuery", {"callback_query_id": query["id"], "text": "Не удалось проверить подписку. Попробуй ещё раз.", "show_alert": True})
        return
    call("answerCallbackQuery", {"callback_query_id": query["id"]})
    if allowed:
        call("sendMessage", {"chat_id": user, "text": OFFER})
    else:
        call("sendMessage", {"chat_id": user, "text": "Подписка пока не подтверждена. Подпишись на канал и нажми кнопку проверки ещё раз.", "reply_markup": KEYBOARD})


@bp.post("/api/telegram/webhook")
def webhook():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if (os.environ.get("TELEGRAM_FUNNEL_ENABLED") != "1"
            or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token)
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", secret)):
        return "", 503
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(supplied.encode(), secret.encode()):
        return "", 403
    update = request.get_json(silent=True)
    if not isinstance(update, dict):
        return "", 400
    try:
        handle_update(update, lambda method, payload: telegram_call(token, method, payload))
    except (RuntimeError, ValueError, TypeError, AttributeError, KeyError):
        return "", 503
    return "", 200
