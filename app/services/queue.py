from datetime import date, datetime
from sqlalchemy.orm import Session
from sqlalchemy import func

from .. import models
from . import notifications


def _today() -> date:
    return date.today()


def next_token_number(db: Session, doctor_id: str, queue_date: date) -> int:
    max_num = (
        db.query(func.max(models.Token.token_number))
        .filter(models.Token.doctor_id == doctor_id, models.Token.queue_date == queue_date)
        .scalar()
    )
    return (max_num or 0) + 1


def waiting_tokens(db: Session, doctor_id: str, queue_date: date = None):
    queue_date = queue_date or _today()
    return (
        db.query(models.Token)
        .filter(
            models.Token.doctor_id == doctor_id,
            models.Token.queue_date == queue_date,
            models.Token.status == models.TokenStatus.WAITING,
        )
        .order_by(models.Token.token_number.asc())
        .all()
    )


def current_serving(db: Session, doctor_id: str, queue_date: date = None):
    queue_date = queue_date or _today()
    return (
        db.query(models.Token)
        .filter(
            models.Token.doctor_id == doctor_id,
            models.Token.queue_date == queue_date,
            models.Token.status == models.TokenStatus.SERVING,
        )
        .first()
    )


def ahead_count(db: Session, doctor_id: str, token_number: int, queue_date: date = None) -> int:
    """How many WAITING tokens have a smaller number than this one (i.e. genuinely ahead in line)."""
    queue_date = queue_date or _today()
    return (
        db.query(models.Token)
        .filter(
            models.Token.doctor_id == doctor_id,
            models.Token.queue_date == queue_date,
            models.Token.status == models.TokenStatus.WAITING,
            models.Token.token_number < token_number,
        )
        .count()
    )


def estimate_wait_minutes(doctor: models.Doctor, ahead: int) -> int:
    return max(0, ahead) * max(1, doctor.avg_consult_minutes or 6)


def create_booking(db: Session, doctor: models.Doctor, patient_name: str, patient_mobile: str, source: models.TokenSource) -> models.Token:
    queue_date = _today()
    token_number = next_token_number(db, doctor.id, queue_date)
    token = models.Token(
        clinic_id=doctor.clinic_id,
        doctor_id=doctor.id,
        queue_date=queue_date,
        token_number=token_number,
        patient_name=patient_name,
        patient_mobile=patient_mobile,
        source=source,
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token


def call_next(db: Session, doctor: models.Doctor) -> models.Token | None:
    """Marks the currently-serving token DONE (if any), then promotes the earliest
    WAITING token to SERVING. Returns the new current-serving token, or None if
    the queue is empty. Fires WhatsApp notifications for patients now approaching."""
    queue_date = _today()
    serving = current_serving(db, doctor.id, queue_date)
    if serving:
        serving.status = models.TokenStatus.DONE
        serving.completed_at = datetime.utcnow()

    nxt = (
        db.query(models.Token)
        .filter(
            models.Token.doctor_id == doctor.id,
            models.Token.queue_date == queue_date,
            models.Token.status == models.TokenStatus.WAITING,
        )
        .order_by(models.Token.token_number.asc())
        .first()
    )
    if nxt:
        nxt.status = models.TokenStatus.SERVING
        nxt.called_at = datetime.utcnow()

    db.commit()
    if nxt:
        db.refresh(nxt)
    notifications.notify_approaching_patients(db, doctor)
    return nxt


def skip_current(db: Session, doctor: models.Doctor) -> models.Token | None:
    queue_date = _today()
    serving = current_serving(db, doctor.id, queue_date)
    if serving:
        serving.status = models.TokenStatus.SKIPPED
        serving.completed_at = datetime.utcnow()
        db.commit()
    return call_next(db, doctor)


def mark_no_show(db: Session, token: models.Token):
    token.status = models.TokenStatus.NO_SHOW
    token.completed_at = datetime.utcnow()
    db.commit()
