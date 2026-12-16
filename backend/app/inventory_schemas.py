from datetime import date
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class InventoryInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class BatchCreate(InventoryInput):
    medication_id: int = Field(gt=0)
    batch_number: str = Field(min_length=1, max_length=60)
    expiry_date: date
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator('batch_number')
    @classmethod
    def normalize_batch(cls, value):
        return value.upper()


class BatchAdjustment(InventoryInput):
    quantity_delta: Decimal = Field(max_digits=12, decimal_places=3)
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator('quantity_delta')
    @classmethod
    def nonzero(cls, value):
        if not value:
            raise ValueError('Quantity change must be nonzero')
        return value


class ExceptionResolution(InventoryInput):
    notes: str = Field(min_length=1, max_length=2000)
