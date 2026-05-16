from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Optional, List


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    parent_id: Optional[int] = None

    @field_validator('name')
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    parent_id: Optional[int] = None

    @field_validator('name')
    @classmethod
    def strip_whitespace(cls, v: str | None) -> str | None:
        if v is not None:
            return v.strip()
        return v


class Department(BaseModel):
    id: int
    name: str
    parent_id: int | None
    created_at: datetime


class DepartmentWithChildren(Department):
    children: List['DepartmentWithChildren'] = []
    employees: List['Employee'] = []


class DepartmentResponse(BaseModel):
    department: Department
    children: List[DepartmentWithChildren] = []
    employees: List['Employee'] = []


from src.schemas.employees import Employee

DepartmentWithChildren.model_rebuild()
DepartmentResponse.model_rebuild()
