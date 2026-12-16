"""Reconcile in-app alerts with source data; never mutate medication orders or outcomes."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select, text, or_, func, case
from app.models import (Notification, ScheduledDose, Prescription, Resident, Medication,
                        AdministrationRecord, InventoryBatch, InventoryException)
from app.services.scheduling import IST, utc, dose_status, order_issue
from app.services.inventory import LOW_STOCK, batch_status

REMINDER = timedelta(minutes=30)
MISSED_HISTORY = timedelta(days=7)


def collect(db, now):
    today = now.astimezone(IST).date()
    desired = {}

    def add(kind, source, title, message, target, day=None, resident_id=None):
        key = f'{kind}:{source}'
        desired[key] = dict(source_key=key, kind=kind, title=title, message=message,
                            target=target, schedule_day=day, resident_id=resident_id)

    issues = {}
    for p in db.scalars(select(Prescription).where(Prescription.status == 'active')):
        issues[p.id] = order_issue(db, p)
        if issues[p.id]:
            add('order_review', p.id, 'Prescription requires doctor review',
                f'Order #{p.id}: {issues[p.id]}', 'schedule', today, p.resident_id)
    rows = db.execute(select(ScheduledDose, Prescription, Resident, Medication, AdministrationRecord)
        .join(Prescription, ScheduledDose.prescription_id == Prescription.id)
        .join(Resident, Prescription.resident_id == Resident.id)
        .join(Medication, Prescription.medication_id == Medication.id)
        .outerjoin(AdministrationRecord, AdministrationRecord.scheduled_dose_id == ScheduledDose.id)
        .where(ScheduledDose.scheduled_at <= now + REMINDER,
               or_(AdministrationRecord.id.is_(None),
                   (AdministrationRecord.outcome == 'missed') & (AdministrationRecord.recorded_at >= now - MISSED_HISTORY)))).all()
    for dose, p, resident, medicine, record in rows:
        if p.id not in issues:
            issues[p.id] = order_issue(db, p)
        status = dose_status(dose, p, record.outcome if record else None, now, issues[p.id])
        if status not in ('upcoming', 'due', 'overdue', 'missed'):
            continue
        local = utc(dose.scheduled_at).astimezone(IST)
        title = {'upcoming': 'Upcoming scheduled dose', 'due': 'Scheduled dose due',
                 'overdue': 'Overdue documentation', 'missed': 'Missed outcome recorded'}[status]
        add(status, dose.id, title,
            f'{resident.full_name} ({resident.resident_code}) · {medicine.name} {medicine.strength} · {local:%d %b %Y %H:%M} IST. Check the authorized workflow.',
            'schedule', local.date(), resident.id)

    stock = db.execute(select(Medication, func.coalesce(func.sum(case(
        (InventoryBatch.expiry_date > today, InventoryBatch.quantity), else_=0)), 0))
        .outerjoin(InventoryBatch, InventoryBatch.medication_id == Medication.id)
        .where(Medication.is_active.is_(True)).group_by(Medication.id)).all()
    for medicine, available in stock:
        if available <= LOW_STOCK:
            kind = 'out_of_stock' if available == 0 else 'low_stock'
            add(kind, medicine.id, 'Out of stock' if not available else 'Low stock',
                f'{medicine.name} {medicine.strength}: {available} {medicine.stock_unit} eligible stock.', 'inventory')
    for batch, medicine in db.execute(select(InventoryBatch, Medication)
        .join(Medication, InventoryBatch.medication_id == Medication.id).where(InventoryBatch.quantity > 0)):
        kind = batch_status(batch, today)
        if kind in ('expired', 'expiring_soon'):
            add(kind, batch.id, 'Expired stock' if kind == 'expired' else 'Stock expiring soon',
                f'{medicine.name} {medicine.strength}, batch {batch.batch_number}: expiry {batch.expiry_date}.', 'inventory')
    for exception in db.scalars(select(InventoryException).where(InventoryException.resolved_at.is_(None))):
        add('inventory_discrepancy', exception.id, 'Inventory discrepancy',
            f'Discrepancy #{exception.id}, administration #{exception.administration_id}: {exception.reason}', 'inventory')
    return desired


def reconcile(db, now=None):
    now = utc(now or datetime.now(timezone.utc))
    # Serialize reconciliation across processes; no medication row locks needed.
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(73413005)'))
    desired = collect(db, now)
    existing = {n.source_key: n for n in db.scalars(select(Notification).where(Notification.resolved_at.is_(None)))}
    for key, row in existing.items():
        if key not in desired:
            row.resolved_at = now
        else:
            for field, value in desired.pop(key).items():
                setattr(row, field, value)
    for values in desired.values():
        db.add(Notification(**values, created_at=now))
    db.flush()
