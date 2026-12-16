import os
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ALGORITHM = 'HS256'
TOKEN_MINUTES = 60
hasher = PasswordHasher()
DUMMY_HASH = hasher.hash('not-a-real-account-password')


def signing_key() -> str:
    key = os.environ.get('JWT_SECRET', '')
    if len(key) < 32:
        raise RuntimeError('JWT_SECRET must contain at least 32 characters')
    return key


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': str(user_id), 'iat': now, 'exp': now + timedelta(minutes=TOKEN_MINUTES),
                       'iss': 'eldermed', 'aud': 'eldermed-api'}, signing_key(), algorithm=ALGORITHM)


def decode_token(token: str) -> int:
    payload = jwt.decode(token, signing_key(), algorithms=[ALGORITHM], issuer='eldermed',
                         audience='eldermed-api', options={'require': ['sub', 'iat', 'exp']})
    return int(payload['sub'])
