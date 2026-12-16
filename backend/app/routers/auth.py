from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth_dependencies import DB, current_user, require_roles, unauthorized
from app.auth_schemas import Login, StaffCreate, Token, UserView
from app.models import AuditLog, User
from app.security import DUMMY_HASH, create_token, hash_password, verify_password

router = APIRouter(prefix='/api', tags=['Authentication and staff'])
Admin = Annotated[User, Depends(require_roles('admin'))]


@router.post('/auth/login', response_model=Token)
def login(data: Login, response: Response, db: DB):
    user = db.scalar(select(User).where(User.email == data.email))
    valid = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.is_active:
        raise unauthorized()
    response.headers['Cache-Control'] = 'no-store'
    return Token(access_token=create_token(user.id))


@router.get('/auth/me', response_model=UserView)
def me(user: Annotated[User, Depends(current_user)]):
    return user


@router.get('/users', response_model=list[UserView])
def list_staff(db: DB, admin: Admin):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post('/users', response_model=UserView, status_code=201)
def create_staff(data: StaffCreate, db: DB, admin: Admin):
    user = User(full_name=data.full_name, email=data.email, role=data.role,
                password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.flush()
        db.add(AuditLog(actor_id=admin.id, action='user_created', entity_type='user', entity_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Account could not be created; email may already exist')
    return user
