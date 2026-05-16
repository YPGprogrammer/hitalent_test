from datetime import datetime, date

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, ForeignKey, DateTime, Date

from src.database import Base


class EmployeeOrm(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    full_name: Mapped[str] = mapped_column(String(200))
    position: Mapped[str] = mapped_column(String(200))
    hired_at: Mapped[date | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column()

    department: Mapped['DepartmentOrm'] = relationship(
        'DepartmentOrm', back_populates='employees'
    )
