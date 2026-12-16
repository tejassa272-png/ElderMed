from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.auth_dependencies import DB, require_roles
from app.models import AdministrationRecord, Medication, Prescription, Resident, ScheduledDose, User
from app.services.scheduling import IST, generate, order_issue, dose_status, utc
from app.routers.administrations import record_view

router = APIRouter(prefix='/api/schedules', tags=['Medication schedules'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Manager = Annotated[User, Depends(require_roles('admin', 'doctor'))]


@router.post('/generate')
def generate_schedule(db: DB, staff: Manager):
    result = generate(db)
    db.commit()
    return result


@router.get('/issues')
def issues(db: DB, staff: Staff):
    result = []
    for p in db.scalars(select(Prescription).where(Prescription.status == 'active').order_by(Prescription.id)):
        issue = order_issue(db, p)
        if issue:
            result.append({'prescription_id': p.id, 'reason': issue})
    return result


@router.get('')
def list_schedule(db: DB, staff: Staff, day: date | None = None,
                  resident_id: Annotated[int | None, Query(gt=0)] = None,
                  offset: Annotated[int, Query(ge=0)] = 0,
                  limit: Annotated[int, Query(ge=1, le=100)] = 50):
    now = datetime.now(timezone.utc)
    day = day or now.astimezone(IST).date()
    start = datetime.combine(day, time.min, IST).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    statement = (select(ScheduledDose, Prescription, Resident, Medication, AdministrationRecord, User)
        .join(Prescription, ScheduledDose.prescription_id == Prescription.id)
        .join(Resident, Prescription.resident_id == Resident.id)
        .join(Medication, Prescription.medication_id == Medication.id)
        .outerjoin(AdministrationRecord, AdministrationRecord.scheduled_dose_id == ScheduledDose.id)
        .outerjoin(User, User.id == AdministrationRecord.recorded_by)
        .where(ScheduledDose.scheduled_at >= start, ScheduledDose.scheduled_at < end))
    if resident_id is not None:
        statement = statement.where(Resident.id == resident_id)
    rows = db.execute(statement.order_by(ScheduledDose.scheduled_at, ScheduledDose.id).offset(offset).limit(limit)).all()
    return [{'id': d.id, 'prescription_id': p.id, 'resident_id': r.id, 'resident_name': r.full_name,
             'resident_code': r.resident_code, 'room_number': r.room_number, 'medication_name': m.name,
             'strength': m.strength, 'dose_amount': str(d.dose_amount), 'dose_unit': d.dose_unit,
             'route': d.route, 'instructions': d.instructions, 'scheduled_at': utc(d.scheduled_at).isoformat(),
             'status': dose_status(d, p, record.outcome if record else None, now, order_issue(db, p)),
             'administration': record_view(record, caregiver, db) if record else None} for d,p,r,m,record,caregiver in rows]
