"""Separate encrypted review store. No external AI or email delivery.
Runtime requires PostgreSQL. SQLite is used only by isolated offline tests.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from contextlib import contextmanager
from dataclasses import asdict
from sqlalchemy import (BigInteger, Boolean, Column, LargeBinary, String, UniqueConstraint,
                        create_engine, select, update, delete, func)
from sqlalchemy.orm import declarative_base, Session
from sqlalchemy.exc import IntegrityError
from cryptography.fernet import Fernet
from v2_feedback_lifecycle import Review, approve, participant_view, submit, MIN_DELAY, TARGET_DELAY

Base = declarative_base()


class Entry(Base):
    __tablename__ = "individual_reviews"
    __table_args__ = (UniqueConstraint("owner", "request_key"),)
    id = Column(String(48), primary_key=True)
    owner = Column(String(64), nullable=False, index=True)
    request_key = Column(String(64), nullable=False)
    fingerprint = Column(String(64), nullable=True)
    submitted_at = Column(BigInteger, nullable=False)
    expires_at = Column(BigInteger, nullable=False, index=True)
    policy = Column(String(80), nullable=False)
    payload = Column(LargeBinary, nullable=True)
    reply = Column(LargeBinary, nullable=True)
    approved_at = Column(BigInteger, nullable=True)
    invited = Column(Boolean, nullable=False, default=False)
    cancelled = Column(Boolean, nullable=False, default=False)


# Separate commercial review credits; not the old AI turn balance.
REVIEW_PLANS = {99000: 20, 199000: 50, 299000: 100}  # Historical initial grants remain readable.
REVIEW_ADDONS = {49000: 10, 89000: 20, 129000: 30}


class ReviewQuota(Base):
    __tablename__ = "individual_review_quota"
    owner = Column(String(64), primary_key=True)
    order_key = Column(String(64), nullable=False, unique=True)
    included = Column(BigInteger, nullable=False)
    remaining = Column(BigInteger, nullable=False)


class ReviewTopup(Base):
    """Minimal durable idempotency ledger for verified add-on payments."""
    __tablename__ = "individual_review_topup"
    order_key = Column(String(64), primary_key=True)
    owner = Column(String(64), nullable=False, index=True)
    credits = Column(BigInteger, nullable=False)


class ReviewTopupReservation(Base):
    """One immutable payment reference per exhausted quota cycle.

    No expiry or replacement until the provider can prove an old link cannot
    be paid. This table does not grant credits or create payment links.
    """
    __tablename__ = "individual_review_topup_reservation"
    owner = Column(String(64), primary_key=True)
    cycle = Column(BigInteger, primary_key=True)
    order_ref = Column(String(64), nullable=False, unique=True)
    price_kopecks = Column(BigInteger, nullable=False)


class ReviewDebit(Base):
    # Minimal idempotency record, independent of encrypted content expiry.
    __tablename__ = "individual_review_debit"
    request_key = Column(String(64), primary_key=True)
    owner = Column(String(64), nullable=False, index=True)


class ReviewMail(Base):
    """Persistent delivery record, separately encrypted recipient, no raw email index."""
    __tablename__ = "individual_review_mail"
    id = Column(String(48), primary_key=True)
    due_at = Column(BigInteger, nullable=False, index=True)
    recipient = Column(LargeBinary, nullable=True)
    state = Column(String(20), nullable=False, default="queued")


class AuthorSession(Base):
    __tablename__ = "individual_author_sessions"
    token_hash = Column(String(64), primary_key=True)
    expires_at = Column(BigInteger, nullable=False, index=True)


class Bucket(Base):
    __tablename__ = "individual_review_rate"
    key = Column(String(64), primary_key=True)
    start = Column(BigInteger, nullable=False)
    count = Column(BigInteger, nullable=False)


class Conflict(Exception):
    pass


class Limit(Exception):
    pass


class Store:
    def __init__(self, engine, encryption_key, identity_key):
        self.engine = engine
        self.cipher = Fernet(encryption_key)
        if len(identity_key) < 32:
            raise ValueError("Identity key too short")
        self.identity_key = identity_key
        Base.metadata.create_all(engine)

    def digest(self, namespace, value):
        return hmac.new(self.identity_key, (namespace + "\0" + value).encode(),
                        hashlib.sha256).hexdigest()

    def owner(self, email):
        return self.digest("owner", email.strip().lower())

    @staticmethod
    def _quota_view(row):
        if row is None:
            return {"included": 0, "remaining": 0, "used": 0, "initialized": False}
        return {"included": row.included, "remaining": row.remaining,
                "used": row.included - row.remaining, "initialized": True}

    def review_quota(self, owner):
        with Session(self.engine) as db:
            return self._quota_view(db.get(ReviewQuota, owner))

    def grant_initial_review_quota(self, owner, verified_order_ref, price_kopecks):
        """Internal primitive only: caller must verify the paid order first.

        One initial course purchase per owner. Approved top-ups use a separate ledger.
        Refunds and upgrades are not implemented.
        """
        if (type(price_kopecks) is not int or price_kopecks not in REVIEW_PLANS
                or not isinstance(verified_order_ref, str)
                or not 1 <= len(verified_order_ref) <= 128):
            raise ValueError("Invalid initial review grant")
        included = REVIEW_PLANS[price_kopecks]
        order_key = self.digest("review-order", verified_order_ref)
        for _ in range(3):
            try:
                with Session(self.engine) as db, db.begin():
                    row = db.get(ReviewQuota, owner, with_for_update=True)
                    if db.get(ReviewTopup, order_key) is not None:
                        raise Conflict("Top-up order cannot be reused")
                    prior = db.execute(select(ReviewQuota).where(
                        ReviewQuota.order_key == order_key)).scalar_one_or_none()
                    if prior is not None:
                        additions = db.scalar(select(func.coalesce(func.sum(ReviewTopup.credits), 0)).where(ReviewTopup.owner == owner))
                        if prior.owner != owner or prior.included - additions != included:
                            raise Conflict("Order already assigned")
                        return self._quota_view(prior)
                    if row is not None:
                        raise Conflict("Initial quota already granted")
                    row = ReviewQuota(owner=owner, order_key=order_key,
                                      included=included, remaining=included)
                    db.add(row)
                    db.flush()
                    return self._quota_view(row)
            except IntegrityError:
                continue
        raise Conflict("Concurrent quota grant")

    def reserve_review_topup(self, owner, price_kopecks):
        """Internal checkout prerequisite; caller authenticates the owner.
        Concurrent retries for the same package reuse one order reference.
        A different package cannot replace a potentially payable order.
        """
        if type(price_kopecks) is not int or price_kopecks not in REVIEW_ADDONS:
            raise ValueError("Invalid review top-up")
        for _ in range(3):
            try:
                with Session(self.engine) as db, db.begin():
                    quota = db.get(ReviewQuota, owner, with_for_update=True)
                    if quota is None or quota.remaining != 0:
                        raise Conflict("Previous package not exhausted")
                    reservation = db.get(ReviewTopupReservation, (owner, quota.included))
                    if reservation is not None:
                        if reservation.price_kopecks != price_kopecks:
                            raise Conflict("Another top-up order is pending")
                        return reservation.order_ref
                    ref = "chayka-v2-addon-" + secrets.token_hex(16)
                    db.add(ReviewTopupReservation(owner=owner, cycle=quota.included,
                                                   order_ref=ref, price_kopecks=price_kopecks))
                    db.flush()
                    return ref
            except IntegrityError:
                continue
        raise Conflict("Concurrent top-up reservation")

    def grant_review_topup(self, owner, verified_order_ref, price_kopecks, *, require_reservation=False):
        """Internal only: caller must verify an actual paid add-on and its owner.
        A new package is available only after the previous balance reaches zero.
        Exact callback retries are safe even after credits have been spent.
        """
        if (type(price_kopecks) is not int or price_kopecks not in REVIEW_ADDONS
                or not isinstance(verified_order_ref, str)
                or not 1 <= len(verified_order_ref) <= 128):
            raise ValueError("Invalid review top-up")
        credits = REVIEW_ADDONS[price_kopecks]
        order_key = self.digest("review-order", verified_order_ref)
        for _ in range(3):
            try:
                with Session(self.engine) as db, db.begin():
                    quota = db.get(ReviewQuota, owner, with_for_update=True)
                    reservation = db.execute(select(ReviewTopupReservation).where(
                        ReviewTopupReservation.order_ref == verified_order_ref)).scalar_one_or_none()
                    if reservation is not None:
                        if reservation.owner != owner or reservation.price_kopecks != price_kopecks:
                            raise Conflict("Top-up reservation does not match")
                    elif require_reservation:
                        raise Conflict("Missing top-up reservation")
                    prior = db.get(ReviewTopup, order_key)
                    if prior is not None:
                        if prior.owner != owner or prior.credits != credits or quota is None:
                            raise Conflict("Top-up order already assigned")
                        return self._quota_view(quota)
                    if db.execute(select(ReviewQuota).where(ReviewQuota.order_key == order_key)).scalar_one_or_none() is not None:
                        raise Conflict("Initial order cannot be reused")
                    if quota is None or quota.remaining != 0:
                        raise Conflict("Previous package not exhausted")
                    current = db.get(ReviewTopupReservation, (owner, quota.included))
                    if current is not None and current.order_ref != verified_order_ref:
                        raise Conflict("Another top-up order is pending")
                    if reservation is not None and reservation.cycle != quota.included:
                        raise Conflict("Stale top-up reservation")
                    quota.included += credits
                    quota.remaining += credits
                    db.add(ReviewTopup(order_key=order_key, owner=owner, credits=credits))
                    db.flush()
                    return self._quota_view(quota)
            except IntegrityError:
                continue
        raise Conflict("Concurrent top-up grant")

    def encrypt(self, value):
        return self.cipher.encrypt(json.dumps(value, ensure_ascii=False).encode())

    def decrypt(self, value):
        return json.loads(self.cipher.decrypt(value).decode())

    def _review(self, row, reveal=False):
        payload = self.decrypt(row.payload) if row.payload else {}
        return Review(submitted_at=row.submitted_at, approved_at=row.approved_at,
                      approved_text=self.decrypt(row.reply) if reveal and row.reply else None,
                      cancelled=row.cancelled, consultation_invited=row.invited,
                      due_at=payload.get("due_at"))

    def _participant(self, row, now):
        result = participant_view(self._review(row, reveal=True), now)
        source = self.decrypt(row.payload)["source"] if row.payload else None
        return dict(id=row.id, source=source, submitted_at=row.submitted_at, expires_at=row.expires_at, **result)

    def purge(self, now):
        with Session(self.engine) as db, db.begin():
            db.execute(delete(ReviewMail).where(ReviewMail.id.in_(select(Entry.id).where(Entry.expires_at <= now))))
            db.execute(delete(Entry).where(Entry.expires_at <= now))
            db.execute(delete(AuthorSession).where(AuthorSession.expires_at <= now))
            db.execute(delete(Bucket).where(Bucket.start <= now - 86400))

    def allow(self, scope, identity, now, maximum, window):
        key = self.digest("rate:" + scope, identity)
        # Unique insert handles first-request races; conditional update handles existing rows.
        for _ in range(3):
            try:
                with Session(self.engine) as db, db.begin():
                    row = db.get(Bucket, key, with_for_update=True)
                    if row is None:
                        db.add(Bucket(key=key, start=now, count=1))
                    elif row.start + window <= now:
                        row.start, row.count = now, 1
                    elif row.count >= maximum:
                        return False
                    else:
                        row.count += 1
                return True
            except IntegrityError:
                continue
        raise RuntimeError("Rate control unavailable")

    def create(self, owner, request_id, source, answer, now, retention, policy, consent, *, ai_consent=False, email=None, enforce_review_quota=False):
        submit(now, consent)
        if retention <= 0 or not policy:
            raise ValueError("Invalid policy")
        key = self.digest("request", owner + ":" + request_id)
        payload = {"source": source, "answer": answer}
        if ai_consent is True:
            payload["ai_consent"] = True
        if email is not None and self.owner(email) != owner:
            raise ValueError("Recipient does not match owner")
        fingerprint = self.digest("payload", json.dumps([policy, payload], ensure_ascii=False, sort_keys=True))
        def existing(db):
            return db.execute(select(Entry).where(Entry.owner == owner, Entry.request_key == key)).scalar_one_or_none()
        try:
            with Session(self.engine) as db, db.begin():
                quota = (db.get(ReviewQuota, owner, with_for_update=True)
                         if enforce_review_quota else None)
                row = existing(db)
                if row is not None:
                    if row.cancelled:
                        raise Conflict("Cancelled request")
                    if row.fingerprint != fingerprint:
                        raise Conflict("Request ID reused with different content")
                    return self._participant(row, now), False
                if enforce_review_quota:
                    if db.get(ReviewDebit, key) is not None:
                        raise Conflict("Request ID already consumed")
                    if quota is None or quota.remaining <= 0:
                        raise Limit("No review credits available")
                    quota.remaining -= 1
                    db.add(ReviewDebit(request_key=key, owner=owner))
                due_at = now + MIN_DELAY + secrets.randbelow(TARGET_DELAY - MIN_DELAY + 1) if email else None
                if due_at is not None:
                    payload["due_at"] = due_at
                row = Entry(id=secrets.token_urlsafe(24), owner=owner, request_key=key,
                            fingerprint=fingerprint, submitted_at=now, expires_at=now+retention,
                            policy=policy, payload=self.encrypt(payload), invited=False, cancelled=False)
                db.add(row)
                if email is not None:
                    db.add(ReviewMail(id=row.id, due_at=due_at, recipient=self.encrypt(email), state="queued"))
                db.flush()
                return self._participant(row, now), True
        except IntegrityError:
            with Session(self.engine) as db:
                row = existing(db)
                if row is None or row.cancelled or row.fingerprint != fingerprint:
                    raise Conflict("Conflicting request")
                return self._participant(row, now), False

    def participant(self, owner, id, now):
        with Session(self.engine) as db:
            row = db.execute(select(Entry).where(Entry.id == id, Entry.owner == owner,
                                                 Entry.expires_at > now)).scalar_one_or_none()
            if row is None:
                return None
            result = self._participant(row, now)
            if row.payload:
                result["answer"] = self.decrypt(row.payload)["answer"]
            return result

    def participant_list(self, owner, now):
        with Session(self.engine) as db:
            rows = db.execute(select(Entry).where(Entry.owner == owner, Entry.expires_at > now)
                              .order_by(Entry.submitted_at.desc(), Entry.id.desc()).limit(100)).scalars()
            return [self._participant(r, now) for r in rows]

    def cancel(self, owner, id, now):
        # Remove the encrypted payload and reply in one transaction. Keep an empty
        # idempotency tombstone until expiry to prevent accidental resubmission.
        with Session(self.engine) as db, db.begin():
            result = db.execute(update(Entry).where(Entry.owner == owner, Entry.id == id,
                Entry.expires_at > now).values(cancelled=True, payload=None, reply=None,
                                                approved_at=None, invited=False, fingerprint=None))
            if result.rowcount == 1:
                db.execute(delete(ReviewMail).where(ReviewMail.id == id))
            return result.rowcount == 1

    def queue(self, now, offset=0):
        with Session(self.engine) as db:
            rows = db.execute(select(Entry).where(Entry.expires_at > now, Entry.cancelled.is_(False),
                              Entry.approved_at.is_(None)).order_by(Entry.submitted_at, Entry.id)
                              .offset(offset).limit(50)).scalars()
            return [{"id": r.id, "submitted_at": r.submitted_at, "expires_at": r.expires_at,
                     "status": participant_view(self._review(r), now)["status"]} for r in rows]

    def author_detail(self, id, now):
        with Session(self.engine) as db:
            r = db.get(Entry, id)
            if r is None or r.cancelled or r.expires_at <= now:
                return None
            return {"id": r.id, "submitted_at": r.submitted_at, "expires_at": r.expires_at,
                    "payload": self.decrypt(r.payload), "approved": r.approved_at is not None,
                    "reply": self.decrypt(r.reply) if r.reply else None, "policy": r.policy}

    def approve(self, id, now, text, invitation, *, author_verified):
        if author_verified is not True:
            raise PermissionError("Author only")
        with Session(self.engine) as db, db.begin():
            r = db.get(Entry, id, with_for_update=True)
            if r is None or r.cancelled or r.expires_at <= now:
                return None
            try:
                reviewed = approve(self._review(r), now, text, author_verified=True,
                                   consultation_invited=invitation)
            except ValueError as exc:
                raise Conflict("Invalid approval") from exc
            result = db.execute(update(Entry).where(Entry.id == id, Entry.cancelled.is_(False),
                Entry.approved_at.is_(None), Entry.expires_at > now).values(
                approved_at=reviewed.approved_at, reply=self.encrypt(reviewed.approved_text),
                invited=reviewed.consultation_invited))
            if result.rowcount != 1:
                raise Conflict("Already changed")
            return {"id": id, "approved_at": now}

    def deliver_due(self, now, sender, limit=20):
        """One claim per review. Ambiguous SMTP failures are never retried automatically."""
        delivered = failed = 0
        with Session(self.engine) as db:
            ids = list(db.execute(select(ReviewMail.id).join(Entry, Entry.id == ReviewMail.id)
                .where(ReviewMail.state == "queued", ReviewMail.due_at <= now,
                       Entry.approved_at.is_not(None), Entry.approved_at <= now,
                       Entry.cancelled.is_(False), Entry.expires_at > now)
                .order_by(ReviewMail.due_at).limit(limit)).scalars())
        for id in ids:
            # Commit claim before any external side effect. A crash leaves "sending"
            # for manual reconciliation; no automatic duplicate delivery.
            with Session(self.engine) as db, db.begin():
                entry = db.get(Entry, id, with_for_update=True)
                mail = db.get(ReviewMail, id, with_for_update=True)
                if (entry is None or mail is None or mail.state != "queued"
                        or mail.due_at > now or entry.cancelled or entry.expires_at <= now
                        or entry.approved_at is None or entry.approved_at > now):
                    continue
                mail.state = "sending"
            with Session(self.engine) as db, db.begin():
                entry = db.get(Entry, id, with_for_update=True)
                mail = db.get(ReviewMail, id, with_for_update=True)
                if entry is None or mail is None or entry.cancelled or mail.state != "sending":
                    continue
                try:
                    recipient = self.decrypt(mail.recipient)
                    if self.owner(recipient) != entry.owner:
                        raise ValueError("Recipient mismatch")
                    text = self.decrypt(entry.reply)
                    sender(recipient, "Индивидуальный разбор курса",
                           text + "\n\nРазбор проверен автором курса Семёном Чайкой.")
                except Exception:
                    mail.state = "failed"
                    failed += 1
                else:
                    mail.state = "sent"
                    mail.recipient = None
                    delivered += 1
        return {"sent": delivered, "failed": failed}

    def author_session(self, now, ttl, version):
        token = secrets.token_urlsafe(40)
        with Session(self.engine) as db, db.begin():
            db.add(AuthorSession(token_hash=self.digest("session:"+version, token), expires_at=now+ttl))
        return token

    def author_valid(self, token, now, version):
        if not isinstance(token, str) or not 1 <= len(token) <= 128:
            return False
        with Session(self.engine) as db:
            row = db.get(AuthorSession, self.digest("session:"+version, token))
            return row is not None and row.expires_at > now

    def author_logout(self, token, version):
        if isinstance(token, str) and 1 <= len(token) <= 128:
            with Session(self.engine) as db, db.begin():
                db.execute(delete(AuthorSession).where(AuthorSession.token_hash == self.digest("session:"+version, token)))
