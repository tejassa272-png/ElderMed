"""Persist fixed daily occurrences, never infer that medication was administered."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Medication, Prescription, PrescriptionTime, Resident, ScheduledDose
from app.services.dose_units import normalize_unit

IST = ZoneInfo('Asia/Kolkata')
HORIZON_DAYS = 7
MAX_DAYS_PER_ORDER = 31
OVERDUE_AFTER = timedelta(minutes=60)  # demonstration reporting threshold, not a clinical window


def utc(value: datetime) -> datetime:
    # SQLite tests return naive timestamps; PostgreSQL timestamptz returns aware values.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def order_issue(db: Session, p: Prescription) -> str | None:
    try:
        normalize_unit(p.dose_unit)
    except ValueError:
        return 'Unsupported dosage unit; doctor must discontinue and replace the order.'
    resident = db.get(Resident, p.resident_id)
    medicine = db.get(Medication, p.medication_id)
    if not resident or not resident.is_active or not medicine or not medicine.is_active:
        return 'Resident or medication is inactive.'
    if db.scalar(select(PrescriptionTime.id).where(PrescriptionTime.prescription_id == p.id).limit(1)) is None:
        return 'No daily timings recorded.'
    return None


def generate(db: Session, now: datetime | None = None) -> dict:
    """One bounded batch per order, in one transaction. Caller commits or rolls back."""
    now = utc(now or datetime.now(timezone.utc))
    today = now.astimezone(IST).date()
    horizon = today + timedelta(days=HORIZON_DAYS - 1)
    created = completed = 0
    blocked = []
    # Lock orders in a stable order; discontinuation uses the same prescription lock.
    orders = db.scalars(select(Prescription).where(Prescription.status == 'active',
        Prescription.start_date <= horizon).order_by(Prescription.id).with_for_update()).all()
    for p in orders:
        issue = order_issue(db, p)
        times = db.scalars(select(PrescriptionTime.dose_time).where(
            PrescriptionTime.prescription_id == p.id).order_by(PrescriptionTime.dose_time)).all()
        if issue or not times:
            blocked.append({'prescription_id': p.id, 'reason': issue or 'No daily timings recorded.'})
            continue
        authorized_at = utc(p.created_at)
        first = max(p.start_date, authorized_at.astimezone(IST).date())
        end = min(horizon, p.end_date) if p.end_date else horizon
        last = db.scalar(select(func.max(ScheduledDose.scheduled_at)).where(ScheduledDose.prescription_id == p.id))
        # Revisit the last populated day, then catch up sequentially after restarts.
        cursor = max(first, utc(last).astimezone(IST).date()) if last else first
        through = min(end, cursor + timedelta(days=MAX_DAYS_PER_ORDER - 1))
        if cursor <= through:
            start_utc = datetime.combine(cursor, time.min, IST).astimezone(timezone.utc)
            end_utc = datetime.combine(through + timedelta(days=1), time.min, IST).astimezone(timezone.utc)
            existing = {utc(t) for t in db.scalars(select(ScheduledDose.scheduled_at).where(
                ScheduledDose.prescription_id == p.id, ScheduledDose.scheduled_at >= start_utc,
                ScheduledDose.scheduled_at < end_utc)).all()}
            while cursor <= through:
                for clock in times:
                    scheduled = datetime.combine(cursor, clock, IST).astimezone(timezone.utc)
                    if scheduled < authorized_at or scheduled in existing:
                        continue
                    db.add(ScheduledDose(prescription_id=p.id, scheduled_at=scheduled,
                        dose_amount=p.dose_amount, dose_unit=normalize_unit(p.dose_unit),
                        route=p.route, instructions=p.instructions))
                    created += 1
                cursor += timedelta(days=1)
        if p.end_date and p.end_date < today and through >= p.end_date:
            p.status = 'completed'
            db.add(AuditLog(actor_id=None, action='prescription_completed', entity_type='prescription', entity_id=p.id,
                            details='Prescription end date passed; administration outcomes remain independent.'))
            completed += 1
    db.flush()
    return {'created': created, 'completed': completed, 'blocked': blocked}


def dose_status(dose, prescription, outcome, now, issue=None):
    if outcome:
        return outcome
    if dose.cancelled_at is not None:
        return 'cancelled'
    if issue or prescription.status == 'discontinued':
        return 'review_required'
    scheduled = utc(dose.scheduled_at)
    if scheduled > now:
        return 'upcoming'
    if now - scheduled >= OVERDUE_AFTER:
        return 'overdue'
    return 'due'
