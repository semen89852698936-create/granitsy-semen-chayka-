"""Separate consultation requests. Only scheduling preferences, no course answers."""
from __future__ import annotations

import json
import secrets
from sqlalchemy import BigInteger, Column, LargeBinary, String, UniqueConstraint, select, update, delete, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from v2_feedback_store import Base, Conflict


class Appointment(Base):
    __tablename__ = "individual_consultations"
    __table_args__ = (UniqueConstraint("owner", "request_key"),)
    id = Column(String(48), primary_key=True)
    owner = Column(String(64), nullable=False, index=True)
    request_key = Column(String(64), nullable=False)
    fingerprint = Column(String(64), nullable=True)
    submitted_at = Column(BigInteger, nullable=False)
    expires_at = Column(BigInteger, nullable=False, index=True)
    policy = Column(String(80), nullable=False)
    payload = Column(LargeBinary, nullable=True)
    state = Column(String(24), nullable=False)
    proposed_at = Column(BigInteger, nullable=True)
    duration = Column(BigInteger, nullable=False)


class Consultations:
    def __init__(self, store):
        self.store = store

    def _view(self, row, detail=False):
        result = dict(id=row.id, submitted_at=row.submitted_at, expires_at=row.expires_at,
                      status=row.state, proposed_at=row.proposed_at, duration_minutes=row.duration)
        if detail and row.payload:
            result.update(self.store.decrypt(row.payload))
        return result

    def create(self, owner, request_id, timezone, slots, now, retention, policy, duration):
        key = self.store.digest("consult-request", owner+":"+request_id)
        payload = {"timezone": timezone, "slots": slots}
        fingerprint = self.store.digest("consult-payload", json.dumps([policy, payload], sort_keys=True))
        def find(db):
            return db.execute(select(Appointment).where(Appointment.owner == owner,
                              Appointment.request_key == key)).scalar_one_or_none()
        def existing(row):
            if row is None or row.state == "cancelled" or row.fingerprint != fingerprint:
                raise Conflict("Changed request")
            return self._view(row, True), False
        try:
            with Session(self.store.engine) as db, db.begin():
                row = find(db)
                if row is not None:
                    return existing(row)
                row = Appointment(id=secrets.token_urlsafe(24), owner=owner, request_key=key,
                                  fingerprint=fingerprint, submitted_at=now, expires_at=now+retention,
                                  policy=policy, payload=self.store.encrypt(payload), state="pending", duration=duration)
                db.add(row)
                db.flush()
                return self._view(row, True), True
        except IntegrityError:
            with Session(self.store.engine) as db:
                return existing(find(db))

    def list(self, now, owner=None, offset=0):
        with Session(self.store.engine) as db:
            q = select(Appointment).where(Appointment.expires_at > now)
            if owner is not None:
                q = q.where(Appointment.owner == owner)
            else:
                q = q.where(Appointment.state != "cancelled")
            rows = db.execute(q.order_by(Appointment.submitted_at.desc(), Appointment.id.desc())
                              .offset(offset).limit(50)).scalars()
            return [self._view(r) for r in rows]

    def get(self, id, now, owner=None):
        with Session(self.store.engine) as db:
            q = select(Appointment).where(Appointment.id == id, Appointment.expires_at > now)
            if owner is not None:
                q = q.where(Appointment.owner == owner)
            row = db.execute(q).scalar_one_or_none()
            if row is None or (owner is None and row.state == "cancelled"):
                return None
            return self._view(row, True)

    def change(self, id, now, operation, *, owner=None, slot=None):
        with Session(self.store.engine) as db, db.begin():
            # Serialize author confirmations. PostgreSQL advisory lock is transaction-scoped.
            if operation == "confirm" and self.store.engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(1837246192)"))
            q = select(Appointment).where(Appointment.id == id, Appointment.expires_at > now)
            if owner is not None:
                q = q.where(Appointment.owner == owner)
            row = db.execute(q.with_for_update()).scalar_one_or_none()
            if row is None or row.state == "cancelled":
                return None
            state = row.state
            if operation == "propose" and owner is None and state in ("pending","proposed","accepted"):
                if type(slot) is not int or slot <= now or slot+row.duration*60 >= row.expires_at:
                    raise ValueError("Invalid future slot")
                row.proposed_at = slot
                row.state = "proposed"
            elif operation == "accept" and owner is not None and state == "proposed":
                if row.proposed_at != slot or slot <= now:
                    raise Conflict("Slot changed or expired")
                row.state = "accepted"
            elif operation == "decline" and owner is not None and state == "proposed":
                if row.proposed_at != slot:
                    raise Conflict("Slot changed")
                row.proposed_at = None
                row.state = "pending"
            elif operation == "confirm" and owner is None and state == "accepted":
                if row.proposed_at != slot or slot <= now:
                    raise Conflict("Slot changed or expired")
                end = slot+row.duration*60
                overlap = db.execute(select(Appointment.id).where(
                    Appointment.id != id, Appointment.state == "confirmed",
                    Appointment.proposed_at < end,
                    Appointment.proposed_at + Appointment.duration*60 > slot)).first()
                if overlap:
                    raise Conflict("Slot already reserved")
                row.state = "confirmed"
            elif operation == "cancel":
                row.state = "cancelled"
                row.payload = None
                row.fingerprint = None
                row.proposed_at = None
            else:
                raise Conflict("Invalid transition")
            db.flush()
            return self._view(row, True)

    def purge(self, now):
        with Session(self.store.engine) as db, db.begin():
            db.execute(delete(Appointment).where(Appointment.expires_at <= now))
