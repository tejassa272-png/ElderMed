"""Inventory bookkeeping only: never infer dose conversions or physical administration."""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from app.models import InventoryBatch, InventoryException, InventoryTransaction, Medication, AuditLog
from app.services.dose_units import normalize_unit
from app.services.scheduling import IST

LOW_STOCK = Decimal('10')
EXPIRY_WARNING_DAYS = 30
MAX_QUANTITY = Decimal('999999999.999')


def batch_status(batch, today):
    if batch.expiry_date <= today:
        return 'expired'
    if not batch.quantity:
        return 'empty'
    if batch.expiry_date <= today + timedelta(days=EXPIRY_WARNING_DAYS):
        return 'expiring_soon'
    return 'available'


def lock_medication(db, medication_id):
    # All stock mutations serialize on the same catalogue row, even when no batches exist.
    return db.scalar(select(Medication).where(Medication.id == medication_id).with_for_update())


def move_stock(db, batch, delta, actor_id, kind, reason, administration_id=None):
    batch.quantity += delta
    db.add(InventoryTransaction(batch_id=batch.id, actor_id=actor_id, kind=kind,
        quantity_delta=delta, balance_after=batch.quantity, reason=reason,
        administration_id=administration_id))


def deduct_for_administration(db, p, dose, record, now):
    medication = lock_medication(db, p.medication_id)
    reason = None
    try:
        if normalize_unit(dose.dose_unit) != normalize_unit(medication.stock_unit):
            reason = 'Dose unit differs from catalogue stock unit; no automatic conversion.'
    except ValueError:
        reason = 'Unsupported catalogue or dose unit; no automatic conversion.'
    today = now.astimezone(IST).date()
    batches = []
    if not reason:
        batches = db.scalars(select(InventoryBatch).where(
            InventoryBatch.medication_id == medication.id, InventoryBatch.expiry_date > today,
            InventoryBatch.quantity > 0).order_by(InventoryBatch.expiry_date, InventoryBatch.id).with_for_update()).all()
        available = sum((b.quantity for b in batches), Decimal(0))
        if available < dose.dose_amount:
            reason = f'Insufficient eligible stock: {available} available, {dose.dose_amount} required ({medication.stock_unit}).'
    if reason:
        # Do not erase a documented actual event just because the stock ledger is inconsistent.
        # All-or-nothing deduction; an administrator must reconcile the physical count.
        db.add(InventoryException(administration_id=record.id, medication_id=medication.id, reason=reason))
        db.add(AuditLog(actor_id=record.recorded_by, action='inventory_discrepancy', entity_type='administration_record', entity_id=record.id, details=reason))
        return
    remaining = dose.dose_amount
    for batch in batches:
        taken = min(remaining, batch.quantity)
        move_stock(db, batch, -taken, record.recorded_by, 'administration', 'Automatic FEFO allocation for recorded administration', record.id)
        remaining -= taken
        if remaining == 0:
            break
    db.add(AuditLog(actor_id=record.recorded_by, action='inventory_deducted', entity_type='administration_record', entity_id=record.id, details='Automatic FEFO stock deduction'))


def administration_inventory(db, record):
    if record.outcome != 'administered':
        return {'status': 'not_applicable', 'reason': None}
    issue = db.scalar(select(InventoryException).where(InventoryException.administration_id == record.id))
    if issue:
        return {'status': 'reconciled' if issue.resolved_at else 'review_required', 'reason': issue.reason}
    tx = db.scalar(select(InventoryTransaction.id).where(InventoryTransaction.administration_id == record.id).limit(1))
    return {'status': 'deducted' if tx is not None else 'not_tracked', 'reason': None}
