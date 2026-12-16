from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from app.auth_dependencies import DB, require_roles
from app.inventory_schemas import BatchCreate, BatchAdjustment, ExceptionResolution
from app.models import AuditLog, InventoryBatch, InventoryException, InventoryTransaction, Medication, User
from app.services.scheduling import IST, utc
from app.services.inventory import LOW_STOCK, MAX_QUANTITY, batch_status, lock_medication, move_stock

router = APIRouter(prefix='/api/inventory', tags=['Inventory'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Admin = Annotated[User, Depends(require_roles('admin'))]

def today():
    return datetime.now(IST).date()

def batch_view(b, day):
    return dict(id=b.id, medication_id=b.medication_id, batch_number=b.batch_number, expiry_date=b.expiry_date, quantity=str(b.quantity), status=batch_status(b, day))

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Inventory conflict; refresh and retry')

@router.get('/summary')
def summary(db: DB, staff: Staff, q: Annotated[str, Query(max_length=150)] = '', offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    query = select(Medication)
    for term in q.split():
        query = query.where(or_(Medication.name.icontains(term, autoescape=True), Medication.strength.icontains(term, autoescape=True)))
    result = []
    day = today()
    for m in db.scalars(query.order_by(Medication.name, Medication.id).offset(offset).limit(limit)):
        batches = db.scalars(select(InventoryBatch).where(InventoryBatch.medication_id == m.id)).all()
        available = sum((b.quantity for b in batches if b.expiry_date > day), Decimal(0))
        expired = sum((b.quantity for b in batches if b.expiry_date <= day), Decimal(0))
        expiring = sum((b.quantity for b in batches if batch_status(b, day) == 'expiring_soon'), Decimal(0))
        result.append(dict(id=m.id, name=m.name, strength=m.strength, form=m.form, stock_unit=m.stock_unit, is_active=m.is_active, available=str(available), expired=str(expired), expiring_soon=str(expiring), status='out_of_stock' if not available else 'low_stock' if available <= LOW_STOCK else 'available'))
    return result

@router.get('/batches')
def batches(db: DB, staff: Staff, medication_id: Annotated[int, Query(gt=0)], offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    rows = db.scalars(select(InventoryBatch).where(InventoryBatch.medication_id == medication_id).order_by(InventoryBatch.expiry_date, InventoryBatch.id).offset(offset).limit(limit))
    return [batch_view(b, today()) for b in rows]

@router.post('/batches', status_code=201)
def create_batch(data: BatchCreate, db: DB, admin: Admin):
    medication = lock_medication(db, data.medication_id)
    if not medication:
        raise HTTPException(404, 'Medication not found')
    if not medication.is_active:
        raise HTTPException(409, 'Cannot receive stock for an inactive medication')
    day = today()
    if data.expiry_date <= day:
        raise HTTPException(422, 'New stock must expire after today')
    batch = InventoryBatch(medication_id=medication.id, batch_number=data.batch_number, expiry_date=data.expiry_date, quantity=Decimal(0))
    db.add(batch)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Batch number already exists; use an adjustment')
    move_stock(db, batch, data.quantity, admin.id, 'receipt', data.reason)
    db.add(AuditLog(actor_id=admin.id, action='inventory_batch_received', entity_type='inventory_batch', entity_id=batch.id, details=data.reason))
    commit(db)
    return batch_view(batch, day)

@router.post('/batches/{batch_id}/adjust')
def adjust(batch_id: int, data: BatchAdjustment, db: DB, admin: Admin):
    mid = db.scalar(select(InventoryBatch.medication_id).where(InventoryBatch.id == batch_id))
    if mid is None:
        raise HTTPException(404, 'Batch not found')
    medication = lock_medication(db, mid)
    batch = db.scalar(select(InventoryBatch).where(InventoryBatch.id == batch_id).with_for_update())
    day = today()
    if data.quantity_delta > 0 and (batch.expiry_date <= day or not medication.is_active):
        raise HTTPException(409, 'Cannot add stock to expired or inactive products')
    if not Decimal(0) <= batch.quantity + data.quantity_delta <= MAX_QUANTITY:
        raise HTTPException(409, 'Adjustment would exceed allowed stock balance')
    move_stock(db, batch, data.quantity_delta, admin.id, 'adjustment', data.reason)
    db.add(AuditLog(actor_id=admin.id, action='inventory_adjusted', entity_type='inventory_batch', entity_id=batch.id, details=data.reason))
    commit(db)
    return batch_view(batch, day)

@router.get('/transactions')
def transactions(db: DB, staff: Staff, medication_id: Annotated[int, Query(gt=0)], offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    rows = db.execute(select(InventoryTransaction, InventoryBatch.batch_number, User.full_name).join(InventoryBatch, InventoryBatch.id == InventoryTransaction.batch_id).join(User, User.id == InventoryTransaction.actor_id).where(InventoryBatch.medication_id == medication_id).order_by(InventoryTransaction.id.desc()).offset(offset).limit(limit))
    return [dict(id=t.id, batch_number=b, actor_name=u, administration_id=t.administration_id, kind=t.kind, quantity_delta=str(t.quantity_delta), balance_after=str(t.balance_after), reason=t.reason, created_at=utc(t.created_at).isoformat()) for t,b,u in rows]

def exception_view(e):
    return dict(id=e.id, administration_id=e.administration_id, medication_id=e.medication_id, reason=e.reason, created_at=utc(e.created_at).isoformat(), resolved_at=utc(e.resolved_at).isoformat() if e.resolved_at else None, resolved_by=e.resolved_by, resolution_notes=e.resolution_notes)

@router.get('/exceptions')
def exceptions(db: DB, staff: Staff, medication_id: Annotated[int | None, Query(gt=0)] = None, open_only: bool = True, offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    query = select(InventoryException)
    if medication_id is not None:
        query = query.where(InventoryException.medication_id == medication_id)
    if open_only:
        query = query.where(InventoryException.resolved_at.is_(None))
    return [exception_view(e) for e in db.scalars(query.order_by(InventoryException.id.desc()).offset(offset).limit(limit))]

@router.post('/exceptions/{exception_id}/resolve')
def resolve(exception_id: int, data: ExceptionResolution, db: DB, admin: Admin):
    issue = db.scalar(select(InventoryException).where(InventoryException.id == exception_id).with_for_update())
    if not issue:
        raise HTTPException(404, 'Inventory discrepancy not found')
    if issue.resolved_at:
        raise HTTPException(409, 'Inventory discrepancy already reconciled')
    issue.resolved_at = datetime.now(timezone.utc)
    issue.resolved_by = admin.id
    issue.resolution_notes = data.notes
    db.add(AuditLog(actor_id=admin.id, action='inventory_discrepancy_resolved', entity_type='inventory_exception', entity_id=issue.id, details=data.notes))
    commit(db)
    return exception_view(issue)
