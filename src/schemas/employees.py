from pydantic import BaseModel, Field, field_validator
from datetime import date, datetime


class EmployeeCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=200)
    position: str = Field(..., min_length=1, max_length=200)
    hired_at: date | None = None

    @field_validator('full_name', 'position')
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


class Employee(BaseModel):
    id: int
    department_id: int
    full_name: str
    position: str
    hired_at: date | None
    created_at: datetime
