from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.services.catalogue import normalize_strength, normalize_form
from app.services.dose_units import normalize_unit


class MedicationCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=150)
    strength: str = Field(min_length=1, max_length=60)
    form: str = Field(min_length=1, max_length=40)
    stock_unit: str = Field(min_length=1, max_length=30)

    @field_validator('name', mode='before')
    @classmethod
    def normalize_label(cls, value):
        if isinstance(value, str):
            return ' '.join(value.split()).casefold()
        return value

    @field_validator('strength', mode='before')
    @classmethod
    def normalize_strength(cls, value):
        return normalize_strength(value) if isinstance(value, str) else value

    @field_validator('form', mode='before')
    @classmethod
    def form_label(cls, value):
        return normalize_form(value) if isinstance(value, str) else value

    @field_validator('stock_unit')
    @classmethod
    def stock_label(cls, value):
        return normalize_unit(value)


class MedicationStatus(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    is_active: bool


class MedicationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    strength: str
    form: str
    stock_unit: str
    is_active: bool
