"""Interactive local bootstrap. Run only from the trusted backend console."""
import getpass
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.database import SessionLocal
from app.models import AuditLog, User
from app.auth_schemas import StaffCreate
from app.security import hash_password


def main():
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.role == 'admin').limit(1)) is not None:
            raise SystemExit('An administrator already exists; bootstrap refused.')
        name = input('Full name: ')
        email = input('Email: ')
        password = getpass.getpass('Password (minimum 12 characters): ')
        if password != getpass.getpass('Confirm password: '):
            raise SystemExit('Passwords do not match.')
        try:
            data = StaffCreate(full_name=name, email=email, password=password, role='doctor')
        except ValueError:
            raise SystemExit('Invalid name, email or password (12–128 characters required).')
        user = User(full_name=data.full_name, email=data.email, password_hash=hash_password(data.password), role='admin')
        db.add(user)
        try:
            db.flush()
            db.add(AuditLog(actor_id=user.id, action='admin_bootstrapped', entity_type='user', entity_id=user.id))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise SystemExit('Account creation failed; email may already exist.')
        print('Administrator created successfully.')


if __name__ == '__main__':
    main()
