from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, ForeignKey

from src.database import Base


class DepartmentOrm(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    created_at: Mapped[datetime] = mapped_column()

    parent: Mapped['DepartmentOrm'] = relationship(
        'DepartmentOrm', remote_side=[id], back_populates='children'
    )
    children: Mapped[list['DepartmentOrm']] = relationship(
        'DepartmentOrm', back_populates='parent', cascade='all, delete-orphan'
    )
    employees: Mapped[list['EmployeeOrm']] = relationship(
        'EmployeeOrm', back_populates='department'
    )
