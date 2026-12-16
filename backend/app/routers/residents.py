from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.auth_dependencies import DB, require_roles
from app.models import AuditLog, Resident, ResidentAllergy, User
from app.resident_schemas import AllergyCreate, AllergyView, ResidentCreate, ResidentDetail, ResidentFields, ResidentView

router = APIRouter(prefix='/api/residents', tags=['Residents'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]
Admin = Annotated[User, Depends(require_roles('admin'))]
AllergyEditor = Annotated[User, Depends(require_roles('admin', 'doctor'))]


def get_resident(db: DB, resident_id: int) -> Resident:
    resident = db.get(Resident, resident_id)
    if resident is None:
        raise HTTPException(404, 'Resident not found')
    return resident


def record_audit(db: DB, actor: User, action: str, entity: str, entity_id: int):
    db.add(AuditLog(actor_id=actor.id, action=action, entity_type=entity, entity_id=entity_id))


def commit_or_conflict(db: DB, message: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, message)


@router.get('', response_model=list[ResidentView])
def list_residents(db: DB, staff: Staff, q: Annotated[str, Query(max_length=120)] = '',
                   offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    statement = select(Resident)
    if q.strip():
        term = q.strip()
        statement = statement.where(or_(Resident.full_name.icontains(term, autoescape=True),
                                       Resident.resident_code.icontains(term, autoescape=True),
                                       Resident.room_number.icontains(term, autoescape=True)))
    return db.scalars(statement.order_by(Resident.full_name, Resident.id).offset(offset).limit(limit)).all()


@router.post('', response_model=ResidentView, status_code=201)
def create_resident(data: ResidentCreate, db: DB, admin: Admin):
    resident = Resident(**data.model_dump())
    db.add(resident)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Resident code already exists')
    record_audit(db, admin, 'resident_created', 'resident', resident.id)
    commit_or_conflict(db, 'Resident could not be created')
    return resident


@router.get('/{resident_id}', response_model=ResidentDetail)
def resident_detail(resident_id: int, db: DB, staff: Staff):
    resident = get_resident(db, resident_id)
    allergies = db.scalars(select(ResidentAllergy).where(ResidentAllergy.resident_id == resident_id)
                           .order_by(ResidentAllergy.substance)).all()
    return ResidentDetail(**ResidentView.model_validate(resident).model_dump(), allergies=allergies)


@router.put('/{resident_id}', response_model=ResidentView)
def update_resident(resident_id: int, data: ResidentFields, db: DB, admin: Admin):
    resident = get_resident(db, resident_id)
    for field, value in data.model_dump().items():
        setattr(resident, field, value)
    record_audit(db, admin, 'resident_updated', 'resident', resident.id)
    commit_or_conflict(db, 'Resident could not be updated')
    return resident


@router.post('/{resident_id}/allergies', response_model=AllergyView, status_code=201)
def add_allergy(resident_id: int, data: AllergyCreate, db: DB, editor: AllergyEditor):
    resident = db.scalar(select(Resident).where(Resident.id == resident_id).with_for_update())
    if resident is None:
        raise HTTPException(404, 'Resident not found')
    allergy = ResidentAllergy(resident_id=resident_id, **data.model_dump())
    db.add(allergy)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'This allergy is already recorded')
    record_audit(db, editor, 'allergy_recorded', 'resident_allergy', allergy.id)
    commit_or_conflict(db, 'Allergy could not be recorded')
    return allergy
