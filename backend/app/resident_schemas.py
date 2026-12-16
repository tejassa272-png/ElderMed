from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResidentFields(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: str = Field(min_length=1, max_length=120)
    date_of_birth: date
    room_number: str = Field(min_length=1, max_length=30)

    @field_validator('date_of_birth')
    @classmethod
    def valid_birth_date(cls, value: date) -> date:
        if value > datetime.now(timezone(timedelta(hours=5, minutes=30))).date():
            raise ValueError('Date of birth cannot be in the future')
        return value


class ResidentCreate(ResidentFields):
    resident_code: str = Field(min_length=1, max_length=30, pattern=r'^[A-Za-z0-9_-]+$')

    @field_validator('resident_code')
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.upper()


class ResidentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    resident_code: str
    full_name: str
    date_of_birth: date
    room_number: str
    is_active: bool
    created_at: datetime


class AllergyCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    substance: str = Field(min_length=1, max_length=150)
    reaction: str | None = Field(default=None, max_length=1000)

    @field_validator('substance')
    @classmethod
    def normalize_substance(cls, value: str) -> str:
        return value.lower()


class AllergyView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    substance: str
    reaction: str | None


class ResidentDetail(ResidentView):
    allergies: list[AllergyView]
