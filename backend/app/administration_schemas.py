from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AdministrationCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    outcome: Literal['administered', 'refused', 'withheld', 'missed']
    notes: str | None = Field(default=None, max_length=2000)
    confirmed: Literal[True]

    @model_validator(mode='after')
    def check_notes(self):
        if self.outcome != 'administered' and not self.notes:
            raise ValueError('A reason is required for refused, withheld or missed outcomes')
        return self
