"""Read-only daily operational overview for authenticated staff."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.auth_dependencies import DB, require_roles
from app.models import AdministrationRecord, InventoryException, Medication, Prescription, Resident, ScheduledDose, User
from app.services.scheduling import IST, dose_status, order_issue, utc

router = APIRouter(prefix='/api/dashboard', tags=['Dashboard'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
STATUSES = ('upcoming', 'due', 'overdue', 'administered', 'refused', 'withheld', 'missed', 'cancelled', 'review_required')
RECORDED = ('administered', 'refused', 'withheld', 'missed')


def counts():
    return dict.fromkeys(STATUSES, 0)


def summarize(statuses):
    total = sum(statuses.values())
    recorded = sum(statuses[key] for key in RECORDED)
    eligible = total - statuses['cancelled'] - statuses['review_required']
    return {'total': total, **statuses, 'recorded': recorded, 'eligible': eligible,
            'documentation_percent': round(100 * recorded / eligible, 1) if eligible else None}


@router.get('/daily')
def daily_dashboard(db: DB, staff: Staff, day: date | None = None):
    now = datetime.now(timezone.utc)
    day = day or now.astimezone(IST).date()
    start = datetime.combine(day, time.min, IST).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    rows = db.execute(select(ScheduledDose, Prescription, Resident, Medication, AdministrationRecord)
        .join(Prescription, ScheduledDose.prescription_id == Prescription.id)
        .join(Resident, Prescription.resident_id == Resident.id)
        .join(Medication, Prescription.medication_id == Medication.id)
        .outerjoin(AdministrationRecord, AdministrationRecord.scheduled_dose_id == ScheduledDose.id)
        .where(ScheduledDose.scheduled_at >= start, ScheduledDose.scheduled_at < end)
        .order_by(ScheduledDose.scheduled_at, ScheduledDose.id)).all()
    totals = counts()
    residents = {}
    issues = {}
    attention = []
    upcoming = []
    for dose, p, resident, medicine, record in rows:
        if p.id not in issues:
            issues[p.id] = order_issue(db, p)
        status = dose_status(dose, p, record.outcome if record else None, now, issues[p.id])
        totals[status] += 1
        group = residents.setdefault(resident.id, {'resident_id': resident.id, 'resident_name': resident.full_name,
            'resident_code': resident.resident_code, 'room_number': resident.room_number, 'counts': counts()})
        group['counts'][status] += 1
        if status in ('due', 'overdue', 'review_required', 'upcoming'):
            item = {'dose_id': dose.id, 'resident_id': resident.id, 'resident_name': resident.full_name,
                    'resident_code': resident.resident_code, 'medication_name': medicine.name, 'strength': medicine.strength,
                    'dose_amount': str(dose.dose_amount), 'dose_unit': dose.dose_unit, 'route': dose.route,
                    'scheduled_at': utc(dose.scheduled_at).isoformat(), 'status': status}
            target = upcoming if status == 'upcoming' else attention
            if len(target) < 10:
                target.append(item)
    # These two counts are facility-wide, not restricted to the selected day.
    blocked_orders = sum(bool(issues[p.id] if p.id in issues else order_issue(db, p))
                         for p in db.scalars(select(Prescription).where(Prescription.status == 'active')))
    open_inventory = db.scalar(select(func.count(InventoryException.id)).where(InventoryException.resolved_at.is_(None)))
    return {'day': day.isoformat(), 'as_of': now.isoformat(), 'counts': summarize(totals),
            'residents': [{**group, 'counts': summarize(group['counts'])} for group in sorted(residents.values(),
                          key=lambda r: (r['resident_name'].casefold(), r['resident_id']))],
            'attention': attention, 'upcoming': upcoming, 'blocked_orders': blocked_orders,
            'open_inventory_exceptions': open_inventory}
