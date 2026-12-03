"""Offline lifecycle rules for individual author feedback. No storage or network."""
from dataclasses import dataclass, replace
from enum import Enum

class Status(str, Enum):
    PENDING = "pending"
    APPROVED_WAITING = "approved_waiting"
    AVAILABLE = "available"
    DELAYED = "delayed"
    CANCELLED = "cancelled"

MIN_DELAY = 30 * 60
TARGET_DELAY = 2 * 3600
SIGNATURE = "Отвечает автор курса Семён Чайка"

@dataclass(frozen=True)
class Review:
    submitted_at: int
    approved_at: int | None = None
    approved_text: str | None = None
    cancelled: bool = False
    consultation_invited: bool = False
    due_at: int | None = None

def submit(now: int, consent: bool) -> Review:
    if consent is not True:
        raise ValueError("Explicit consent required")
    return Review(submitted_at=now)

def approve(review: Review, now: int, text: str, *, author_verified: bool,
            consultation_invited: bool = False) -> Review:
    if author_verified is not True:
        raise PermissionError("Personal author approval required")
    if review.cancelled or review.approved_at is not None or now < review.submitted_at:
        raise ValueError("Invalid transition")
    if not isinstance(text, str) or not text.strip() or len(text) > 12000:
        raise ValueError("Invalid reply")
    if type(consultation_invited) is not bool:
        raise ValueError("Invalid invitation")
    return replace(review, approved_at=now, approved_text=text.strip(),
                   consultation_invited=consultation_invited)

def cancel(review: Review) -> Review:
    return replace(review, cancelled=True, approved_text=None,
                   consultation_invited=False)

def status(review: Review, now: int) -> Status:
    if review.cancelled:
        return Status.CANCELLED
    if review.approved_at is not None:
        if now >= max(review.due_at if review.due_at is not None else review.submitted_at + MIN_DELAY, review.approved_at):
            return Status.AVAILABLE
        return Status.APPROVED_WAITING
    if now >= review.submitted_at + TARGET_DELAY:
        return Status.DELAYED
    return Status.PENDING

def participant_view(review: Review, now: int) -> dict:
    state = status(review, now)
    # Never expose draft text, author signature or invitations before release.
    result = {"status": state.value}
    if state == Status.DELAYED:
        result["message"] = "Индивидуальный разбор задерживается. Ответ появится после проверки автором."
    if state == Status.AVAILABLE:
        result.update(text=review.approved_text, signature=SIGNATURE,
                      consultation_invited=review.consultation_invited)
    return result
