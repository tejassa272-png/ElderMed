from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal['admin', 'doctor', 'caregiver', 'family']


class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator('email')
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class StaffCreate(Login):
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    role: Literal['doctor', 'caregiver']

    @field_validator('email')
    @classmethod
    def check_email(cls, value: str) -> str:
        local, sep, domain = value.partition('@')
        if not sep or not local or not domain or '@' in domain or '.' not in domain or any(c.isspace() for c in value):
            raise ValueError('Enter a valid email address')
        return value

    @field_validator('full_name')
    @classmethod
    def check_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('Name cannot be blank')
        return value.strip()


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: Role
    is_active: bool


class Token(BaseModel):
    access_token: str
    token_type: Literal['bearer'] = 'bearer'
