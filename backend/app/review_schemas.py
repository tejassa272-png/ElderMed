from typing import Literal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.prescription_schemas import PrescriptionOrder


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    resident_confirmed: Literal[True]
    image_reviewed: Literal[True]
    allergy_ids: list[int] = Field(max_length=1000)
    orders: list[PrescriptionOrder] = Field(min_length=1, max_length=20)
    notes: str = Field(default='', max_length=2000)

    @model_validator(mode='after')
    def unique_products(self):
        if len({o.medication_id for o in self.orders}) != len(self.orders):
            raise ValueError('Select each catalogue product only once per document')
        return self


class RejectionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=2000)


class ReviewView(BaseModel):
    decision: Literal['approved', 'rejected']
    reviewed_by: int
    reviewed_at: datetime
    notes: str
    prescription_ids: list[int]
