"""Explicit, revocable family access. Never reuse facility-wide staff endpoints."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Response, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.auth_dependencies import DB, require_roles
from app.auth_schemas import StaffCreate
from app.models import (User, Resident, FamilyLink, AuditLog, Prescription, PrescriptionTime,
                        Medication, ScheduledDose, AdministrationRecord)
from app.security import hash_password
from app.services.scheduling import IST, utc, dose_status, order_issue

router = APIRouter(prefix='/api/family', tags=['Family access'])
Admin = Annotated[User, Depends(require_roles('admin'))]
Family = Annotated[User, Depends(require_roles('family'))]

class LinkInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    resident_id: int = Field(gt=0)
    relationship: str = Field(min_length=1, max_length=80)
    authorized: Literal[True]

class FamilyCreate(StaffCreate):
    role: Literal['family'] = 'family'
    link: LinkInput


def active_resident(db, resident_id):
    resident = db.get(Resident, resident_id)
    if resident is None or not resident.is_active:
        raise HTTPException(404, 'Active resident not found')
    return resident


def commit(db):
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Account or access link conflicts with an existing record')


def audit(db, admin, action, user_id, resident_id):
    db.add(AuditLog(actor_id=admin.id, action=action, entity_type='user', entity_id=user_id,
                    details=f'Resident ID: {resident_id}'))


def grant(db, admin, user_id, data):
    active_resident(db, data.resident_id)
    link = db.get(FamilyLink, (user_id, data.resident_id))
    if link and link.revoked_at is None:
        raise HTTPException(409, 'Access already granted')
    if link is None:
        link = FamilyLink(user_id=user_id, resident_id=data.resident_id)
        db.add(link)
    link.relationship = data.relationship
    link.granted_by = admin.id
    link.granted_at = datetime.now(timezone.utc)
    link.revoked_at = None
    audit(db, admin, 'family_access_granted', user_id, data.resident_id)


@router.post('/accounts', status_code=201)
def create_account(data: FamilyCreate, db: DB, admin: Admin):
    active_resident(db, data.link.resident_id)
    user = User(full_name=data.full_name, email=data.email, role='family', password_hash=hash_password(data.password))
    db.add(user)
    try: db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Email already exists')
    grant(db, admin, user.id, data.link)
    audit(db, admin, 'family_account_created', user.id, data.link.resident_id)
    commit(db)
    return {'id': user.id, 'full_name': user.full_name, 'email': user.email}


@router.get('/accounts')
def accounts(db: DB, admin: Admin):
    users = db.scalars(select(User).where(User.role == 'family').order_by(User.id)).all()
    return [{'id': u.id, 'full_name': u.full_name, 'email': u.email, 'links': [
        {'resident_id': r.id, 'resident_name': r.full_name, 'resident_code': r.resident_code,
         'relationship': link.relationship, 'active': link.revoked_at is None and r.is_active}
        for link,r in db.execute(select(FamilyLink, Resident).join(Resident, FamilyLink.resident_id == Resident.id)
            .where(FamilyLink.user_id == u.id).order_by(Resident.full_name))]} for u in users]


@router.post('/accounts/{user_id}/links', status_code=201)
def add_link(user_id: int, data: LinkInput, db: DB, admin: Admin):
    user = db.scalar(select(User).where(User.id == user_id, User.role == 'family', User.is_active.is_(True)).with_for_update())
    if not user: raise HTTPException(404, 'Family account not found')
    grant(db, admin, user.id, data)
    commit(db)
    return {'granted': True}


@router.delete('/accounts/{user_id}/links/{resident_id}')
def revoke(user_id: int, resident_id: int, db: DB, admin: Admin):
    user = db.scalar(select(User).where(User.id == user_id, User.role == 'family').with_for_update())
    link = db.get(FamilyLink, (user_id, resident_id)) if user else None
    if not link or link.revoked_at is not None: raise HTTPException(404, 'Active access link not found')
    link.revoked_at = datetime.now(timezone.utc)
    audit(db, admin, 'family_access_revoked', user_id, resident_id)
    commit(db)
    return {'revoked': True}


def linked(db, user_id):
    return select(Resident, FamilyLink).join(FamilyLink, FamilyLink.resident_id == Resident.id).where(
        FamilyLink.user_id == user_id, FamilyLink.revoked_at.is_(None), Resident.is_active.is_(True))


@router.get('/residents')
def my_residents(db: DB, family: Family, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return [{'id': r.id, 'full_name': r.full_name, 'resident_code': r.resident_code, 'relationship': link.relationship}
            for r,link in db.execute(linked(db, family.id).order_by(Resident.full_name))]


@router.get('/residents/{resident_id}')
def resident_care(resident_id: int, db: DB, family: Family, response: Response, day: date | None = None,
                  offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    # Check authorization at the resource boundary, including after revocation.
    if db.execute(linked(db, family.id).where(Resident.id == resident_id)).first() is None:
        raise HTTPException(404, 'Resident not found')
    response.headers['Cache-Control'] = 'no-store'
    now = datetime.now(timezone.utc)
    day = day or now.astimezone(IST).date()
    if abs((day - now.astimezone(IST).date()).days) > 366:
        raise HTTPException(422, 'Choose a date within one year of today')
    start = datetime.combine(day, time.min, IST).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    orders = []
    for p,m,doctor in db.execute(select(Prescription, Medication, User).join(Medication, Prescription.medication_id == Medication.id)
        .join(User, Prescription.prescribed_by == User.id).where(Prescription.resident_id == resident_id,
        Prescription.status == 'active').order_by(Prescription.id)):
        if order_issue(db,p): continue
        orders.append({'id':p.id,'medication':m.name,'strength':m.strength,'doctor':doctor.full_name,
            'dose_amount':str(p.dose_amount),'dose_unit':p.dose_unit,'route':p.route,'instructions':p.instructions,
            'start_date':p.start_date,'end_date':p.end_date,'times':list(db.scalars(select(PrescriptionTime.dose_time)
                .where(PrescriptionTime.prescription_id == p.id).order_by(PrescriptionTime.dose_time)))})
    rows = db.execute(select(ScheduledDose, Prescription, Medication, AdministrationRecord)
        .join(Prescription, ScheduledDose.prescription_id == Prescription.id)
        .join(Medication, Prescription.medication_id == Medication.id)
        .outerjoin(AdministrationRecord, AdministrationRecord.scheduled_dose_id == ScheduledDose.id)
        .where(Prescription.resident_id == resident_id, ScheduledDose.scheduled_at >= start, ScheduledDose.scheduled_at < end)
        .order_by(ScheduledDose.scheduled_at, ScheduledDose.id).offset(offset).limit(limit+1)).all()
    return {'day':day,'orders':orders,'has_more':len(rows)>limit,'doses':[
        {'id':d.id,'medication':m.name,'strength':m.strength,'scheduled_at':utc(d.scheduled_at),
         'status':dose_status(d,p,a.outcome if a else None,now,order_issue(db,p)),
         'recorded_at':utc(a.recorded_at) if a else None,
         'administered_at':utc(a.administered_at) if a and a.administered_at else None}
        for d,p,m,a in rows[:limit]]}
