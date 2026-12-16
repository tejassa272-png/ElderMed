from datetime import date, datetime, time
from decimal import Decimal
import re
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


from app.services.dose_units import normalize_unit


def local_today() -> date:
    return datetime.now(ZoneInfo('Asia/Kolkata')).date()


class PrescriptionOrder(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    medication_id: int = Field(gt=0, strict=True)
    dose_amount: Decimal = Field(gt=0, max_digits=10, decimal_places=3)
    dose_unit: str = Field(min_length=1, max_length=30)
    route: str = Field(min_length=1, max_length=40)
    instructions: str | None = Field(default=None, max_length=2000)
    start_date: date
    end_date: date | None = None
    times: list[time] = Field(min_length=1, max_length=24)
    allergies_reviewed: Literal[True]

    @field_validator('dose_unit')
    @classmethod
    def valid_unit(cls, value):
        return normalize_unit(value)

    @field_validator('times', mode='before')
    @classmethod
    def valid_times(cls, value):
        if not isinstance(value, list) or any(not isinstance(t, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', t) for t in value):
            raise ValueError('Use local daily times in HH:MM format')
        return value

    @model_validator(mode='after')
    def validate_schedule(self):
        if self.start_date < local_today():
            raise ValueError('Start date cannot be in the past')
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError('End date cannot precede start date')
        if len(set(self.times)) != len(self.times):
            raise ValueError('Daily times must be unique')
        return self


class PrescriptionCreate(PrescriptionOrder):
    resident_id: int = Field(gt=0, strict=True)


class DiscontinueRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


class PrescriptionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    resident_id: int
    resident_name: str
    resident_code: str
    medication_id: int
    medication_name: str
    strength: str
    form: str
    prescribed_by: int
    doctor_name: str
    dose_amount: Decimal
    dose_unit: str
    route: str
    instructions: str | None
    start_date: date
    end_date: date | None
    status: str
    created_at: datetime
    times: list[time]
