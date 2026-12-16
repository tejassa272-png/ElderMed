from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError

from app.auth_dependencies import DB, require_roles
from app.medication_schemas import MedicationCreate, MedicationStatus, MedicationView
from app.models import AuditLog, Medication, Prescription, User
from app.services.catalogue import product_key

router = APIRouter(prefix='/api/medications', tags=['Medications'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Admin = Annotated[User, Depends(require_roles('admin'))]


@router.get('', response_model=list[MedicationView])
def list_medications(db: DB, staff: Staff, q: Annotated[str, Query(max_length=150)] = '',
                     active: bool | None = None, offset: Annotated[int, Query(ge=0)] = 0,
                     limit: Annotated[int, Query(ge=1, le=100)] = 50):
    statement = select(Medication)
    if active is not None:
        statement = statement.where(Medication.is_active == active)
    # Match every search token against at least one catalogue field.
    for term in q.split():
        statement = statement.where(or_(*(field.icontains(term, autoescape=True) for field in
            (Medication.name, Medication.strength, Medication.form, Medication.stock_unit))))
    return db.scalars(statement.order_by(Medication.name, Medication.strength, Medication.form,
                                         Medication.id).offset(offset).limit(limit)).all()


@router.post('', response_model=MedicationView, status_code=201)
def create_medication(data: MedicationCreate, db: DB, admin: Admin):
    # Serialize catalogue creation in PostgreSQL, including legacy duplicate checks.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(45316001)"))
    key = product_key(data.name, data.strength, data.form)
    existing = db.scalars(select(Medication).where(Medication.name == data.name)).all()
    if any(product_key(m.name, m.strength, m.form) == key for m in existing):
        raise HTTPException(409, "Equivalent catalogue label already exists; use the existing product or ask the administrator to review duplicates")
    medication = Medication(**data.model_dump())
    db.add(medication)
    try:
        db.flush()
        db.add(AuditLog(actor_id=admin.id, action='medication_created',
                        entity_type='medication', entity_id=medication.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Medication with this name, strength and form already exists')
    return medication


@router.get('/{medication_id}', response_model=MedicationView)
def medication_detail(medication_id: int, db: DB, staff: Staff):
    medication = db.get(Medication, medication_id)
    if medication is None:
        raise HTTPException(404, 'Medication not found')
    return medication


@router.patch('/{medication_id}/status', response_model=MedicationView)
def change_status(medication_id: int, data: MedicationStatus, db: DB, admin: Admin):
    medication = db.scalar(select(Medication).where(Medication.id == medication_id).with_for_update())
    if medication is None:
        raise HTTPException(404, 'Medication not found')
    if medication.is_active == data.is_active:
        return medication
    if not data.is_active and db.scalar(select(Prescription.id).where(
            Prescription.medication_id == medication_id, Prescription.status == 'active').limit(1)) is not None:
        raise HTTPException(409, 'Cannot deactivate a medication referenced by an active prescription')
    medication.is_active = data.is_active
    db.add(AuditLog(actor_id=admin.id, action='medication_activated' if data.is_active else 'medication_deactivated',
                    entity_type='medication', entity_id=medication.id))
    db.commit()
    return medication
