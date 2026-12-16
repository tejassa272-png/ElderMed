from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError

from app.auth_dependencies import DB, require_roles
from app.models import (AdministrationRecord, AuditLog, Medication, Prescription,
                        PrescriptionTime, Resident, ScheduledDose, User)
from app.prescription_schemas import DiscontinueRequest, PrescriptionCreate, PrescriptionView
from app.services.catalogue import product_key

router = APIRouter(prefix='/api/prescriptions', tags=['Prescriptions'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Doctor = Annotated[User, Depends(require_roles('doctor'))]


def view(db: DB, prescription: Prescription) -> PrescriptionView:
    resident = db.get(Resident, prescription.resident_id)
    medication = db.get(Medication, prescription.medication_id)
    doctor = db.get(User, prescription.prescribed_by)
    times = db.scalars(select(PrescriptionTime.dose_time).where(
        PrescriptionTime.prescription_id == prescription.id).order_by(PrescriptionTime.dose_time)).all()
    return PrescriptionView(**{column.name: getattr(prescription, column.name)
                               for column in Prescription.__table__.columns},
                            resident_name=resident.full_name, resident_code=resident.resident_code,
                            medication_name=medication.name, strength=medication.strength,
                            form=medication.form, doctor_name=doctor.full_name, times=times)


@router.get('', response_model=list[PrescriptionView])
def list_prescriptions(db: DB, staff: Staff, resident_id: Annotated[int | None, Query(gt=0)] = None,
                       status: Literal['active', 'discontinued', 'completed'] | None = None,
                       offset: Annotated[int, Query(ge=0)] = 0,
                       limit: Annotated[int, Query(ge=1, le=100)] = 50):
    statement = select(Prescription)
    if resident_id is not None:
        statement = statement.where(Prescription.resident_id == resident_id)
    if status is not None:
        statement = statement.where(Prescription.status == status)
    rows = db.scalars(statement.order_by(Prescription.id.desc()).offset(offset).limit(limit)).all()
    return [view(db, row) for row in rows]


def stage_prescription(data: PrescriptionCreate, db: DB, doctor: User) -> Prescription:
    """Validate and stage an order; the caller owns the transaction."""
    # Serialize creation for a resident/product and coordinate with catalogue deactivation.
    resident = db.scalar(select(Resident).where(Resident.id == data.resident_id).with_for_update())
    medication = db.scalar(select(Medication).where(Medication.id == data.medication_id).with_for_update())
    if resident is None or medication is None:
        raise HTTPException(404, 'Resident or medication not found')
    if not resident.is_active or not medication.is_active:
        raise HTTPException(409, 'Resident and medication must both be active')
    # Legacy spacing/form variants remain distinct stock IDs but cannot bypass overlap checks.
    key = product_key(medication.name, medication.strength, medication.form)
    equivalent_ids = [m.id for m in db.scalars(select(Medication).where(Medication.name == medication.name))
                      if product_key(m.name, m.strength, m.form) == key]
    overlap = select(Prescription.id).where(
        Prescription.resident_id == data.resident_id,
        Prescription.medication_id.in_(equivalent_ids),
        Prescription.status == 'active',
        or_(Prescription.end_date.is_(None), Prescription.end_date >= data.start_date))
    if data.end_date is not None:
        overlap = overlap.where(Prescription.start_date <= data.end_date)
    if db.scalar(overlap.limit(1)) is not None:
        raise HTTPException(409, 'An active prescription for this product overlaps these dates')
    prescription = Prescription(**data.model_dump(exclude={'times', 'allergies_reviewed'}),
                                prescribed_by=doctor.id)
    db.add(prescription)
    db.flush()
    db.add_all([PrescriptionTime(prescription_id=prescription.id, dose_time=t) for t in data.times])
    db.add(AuditLog(actor_id=doctor.id, action='prescription_created', entity_type='prescription',
                    entity_id=prescription.id, details='Doctor confirmed allergy review'))
    return prescription


@router.post('', response_model=PrescriptionView, status_code=201)
def create_prescription(data: PrescriptionCreate, db: DB, doctor: Doctor):
    try:
        prescription = stage_prescription(data, db, doctor)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Prescription could not be saved')
    return view(db, prescription)


@router.get('/{prescription_id}', response_model=PrescriptionView)
def prescription_detail(prescription_id: int, db: DB, staff: Staff):
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(404, 'Prescription not found')
    return view(db, prescription)


@router.post('/{prescription_id}/discontinue', response_model=PrescriptionView)
def discontinue(prescription_id: int, data: DiscontinueRequest, db: DB, doctor: Doctor):
    prescription = db.scalar(select(Prescription).where(Prescription.id == prescription_id).with_for_update())
    if prescription is None:
        raise HTTPException(404, 'Prescription not found')
    if prescription.status != 'active':
        raise HTTPException(409, 'Only active prescriptions can be discontinued')
    prescription.status = 'discontinued'
    now = datetime.now(timezone.utc)
    # Preserve earlier and already documented occurrences. Future scheduler/admin logic
    # must acquire the prescription lock and recheck status before writing doses.
    db.execute(update(ScheduledDose).where(
        ScheduledDose.prescription_id == prescription.id,
        ScheduledDose.scheduled_at >= now, ScheduledDose.cancelled_at.is_(None),
        ~select(AdministrationRecord.id).where(AdministrationRecord.scheduled_dose_id == ScheduledDose.id).exists()
    ).values(cancelled_at=now))
    db.add(AuditLog(actor_id=doctor.id, action='prescription_discontinued', entity_type='prescription',
                    entity_id=prescription.id, details=data.reason))
    db.commit()
    return view(db, prescription)
