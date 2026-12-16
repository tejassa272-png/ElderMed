from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.administration_schemas import AdministrationCreate
from app.auth_dependencies import DB, require_roles
from app.models import AdministrationRecord, AuditLog, Prescription, ScheduledDose, User
from app.services.dose_units import normalize_unit
from app.services.scheduling import IST, OVERDUE_AFTER, order_issue, utc

from app.services.inventory import deduct_for_administration, administration_inventory

router = APIRouter(prefix='/api/schedules', tags=['Medication administration'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Caregiver = Annotated[User, Depends(require_roles('caregiver'))]


def record_view(record: AdministrationRecord, caregiver: User, db: DB) -> dict:
    return {'id': record.id, 'scheduled_dose_id': record.scheduled_dose_id,
            'recorded_by': record.recorded_by, 'caregiver_name': caregiver.full_name,
            'outcome': record.outcome,
            'administered_at': utc(record.administered_at).isoformat() if record.administered_at else None,
            'recorded_at': utc(record.recorded_at).isoformat(), 'notes': record.notes, 'inventory': administration_inventory(db, record)}


@router.get('/{dose_id}/administration')
def get_record(dose_id: int, db: DB, staff: Staff):
    record = db.scalar(select(AdministrationRecord).where(AdministrationRecord.scheduled_dose_id == dose_id))
    if record is None:
        raise HTTPException(404, 'No administration record for this dose')
    return record_view(record, db.get(User, record.recorded_by), db)


@router.post('/{dose_id}/administration', status_code=201)
def record_administration(dose_id: int, data: AdministrationCreate, db: DB, caregiver: Caregiver):
    # Lock the prescription first, in the same order used by discontinuation and scheduling.
    prescription_id = db.scalar(select(ScheduledDose.prescription_id).where(ScheduledDose.id == dose_id))
    if prescription_id is None:
        raise HTTPException(404, 'Scheduled dose not found')
    p = db.scalar(select(Prescription).where(Prescription.id == prescription_id).with_for_update())
    dose = db.scalar(select(ScheduledDose).where(ScheduledDose.id == dose_id).with_for_update())
    if db.scalar(select(AdministrationRecord.id).where(AdministrationRecord.scheduled_dose_id == dose_id)) is not None:
        raise HTTPException(409, 'An outcome has already been recorded for this dose')
    if dose.cancelled_at is not None or p.status == 'discontinued' or order_issue(db, p):
        raise HTTPException(409, 'This dose is cancelled or requires doctor review; recording is blocked')
    try:
        normalize_unit(dose.dose_unit)
    except ValueError:
        raise HTTPException(409, 'Unsupported scheduled dose unit; doctor review required')
    now = datetime.now(timezone.utc)
    scheduled = utc(dose.scheduled_at)
    if scheduled > now:
        raise HTTPException(409, 'Cannot record an outcome for a future scheduled dose')
    if data.outcome == 'missed' and now - scheduled < OVERDUE_AFTER:
        raise HTTPException(409, 'Missed outcome requires the demonstration overdue threshold to have passed')
    if data.outcome == 'administered':
        # This MVP records an actual event occurring now, not a historical administration.
        if p.status != 'active' or scheduled.astimezone(IST).date() != now.astimezone(IST).date() or (p.end_date and p.end_date < now.astimezone(IST).date()):
            raise HTTPException(409, 'Record-now administration is only available for active orders on the current IST date; seek doctor review for historical events')
        if now - scheduled >= OVERDUE_AFTER and not data.notes:
            raise HTTPException(422, 'Notes are required when documenting an overdue administration')
    record = AdministrationRecord(scheduled_dose_id=dose.id, recorded_by=caregiver.id,
                                  outcome=data.outcome, administered_at=now if data.outcome == 'administered' else None,
                                  notes=data.notes or None, recorded_at=now)
    try:
        db.add(record)
        db.flush()
        if data.outcome == 'administered':
            deduct_for_administration(db, p, dose, record, now)
        db.add(AuditLog(actor_id=caregiver.id, action='medication_outcome_recorded',
                        entity_type='administration_record', entity_id=record.id,
                        details=f'Scheduled dose #{dose.id}; outcome: {data.outcome}'))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Outcome could not be saved; refresh the schedule before retrying')
    return record_view(record, caregiver, db)
