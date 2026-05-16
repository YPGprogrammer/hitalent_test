from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.database import get_session
from src.models.departments import DepartmentOrm
from src.models.employees import EmployeeOrm
from src.schemas.departments import (
    Department,
    DepartmentCreate,
    DepartmentResponse,
    DepartmentUpdate,
    DepartmentWithChildren,
)
from src.schemas.employees import Employee, EmployeeCreate


router = APIRouter(prefix="/departments", tags=["Подразделения"])


async def check_department_exists(session: AsyncSession, department_id: int) -> DepartmentOrm:
    result = await session.execute(
        select(DepartmentOrm).where(DepartmentOrm.id == department_id)
    )
    department = result.scalar_one_or_none()
    if not department:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Department with id {department_id} not found"
        )
    return department


async def check_name_unique(
    session: AsyncSession,
    name: str,
    parent_id: Optional[int],
    exclude_id: Optional[int] = None,
) -> None:
    query = select(DepartmentOrm).where(
        DepartmentOrm.name == name,
        DepartmentOrm.parent_id == parent_id,
    )
    if exclude_id:
        query = query.where(DepartmentOrm.id != exclude_id)
    result = await session.execute(query)
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Department with name '{name}' already exists in this parent",
        )


async def check_cycle(session: AsyncSession, department_id: int, new_parent_id: int) -> None:
    if department_id == new_parent_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Department cannot be its own parent",
        )
    current = await session.get(DepartmentOrm, new_parent_id)
    while current is not None:
        if current.id == department_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot create cycle in department tree",
            )
        if current.parent_id is None:
            break
        current = await session.get(DepartmentOrm, current.parent_id)


async def build_department_tree(
    department: DepartmentOrm, depth: int, current_depth: int = 0
) -> DepartmentWithChildren:
    employees_data = [
        Employee(
            id=emp.id,
            department_id=emp.department_id,
            full_name=emp.full_name,
            position=emp.position,
            hired_at=emp.hired_at,
            created_at=emp.created_at,
        )
        for emp in sorted(department.employees, key=lambda x: (x.created_at, x.full_name))
    ]

    children_data = []
    if current_depth < depth and department.children:
        for child in department.children:
            children_data.append(
                await build_department_tree(child, depth, current_depth + 1)
            )

    return DepartmentWithChildren(
        id=department.id,
        name=department.name,
        parent_id=department.parent_id,
        created_at=department.created_at,
        children=children_data,
        employees=employees_data,
    )



@router.post("/", summary="Создать подразделение", response_model=Department)
async def create_department(
    department_data: DepartmentCreate,
    session: AsyncSession = Depends(get_session),
) -> Department:
    if department_data.parent_id:
        await check_department_exists(session, department_data.parent_id)

    await check_name_unique(session, department_data.name, department_data.parent_id)

    new_department = DepartmentOrm(
        name=department_data.name,
        parent_id=department_data.parent_id,
        created_at=datetime.utcnow(),
    )
    session.add(new_department)
    try:
        await session.commit()
        await session.refresh(new_department)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation",
        )

    return Department(
        id=new_department.id,
        name=new_department.name,
        parent_id=new_department.parent_id,
        created_at=new_department.created_at,
    )


@router.post(
    "/{department_id}/employees/",
    summary="Создать сотрудника в подразделении",
    response_model=Employee,
)
async def create_employee(
    department_id: int,
    employee_data: EmployeeCreate,
    session: AsyncSession = Depends(get_session),
) -> Employee:
    await check_department_exists(session, department_id)

    new_employee = EmployeeOrm(
        department_id=department_id,
        full_name=employee_data.full_name,
        position=employee_data.position,
        hired_at=employee_data.hired_at,
        created_at=datetime.utcnow(),
    )
    session.add(new_employee)
    try:
        await session.commit()
        await session.refresh(new_employee)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation",
        )

    return Employee(
        id=new_employee.id,
        department_id=new_employee.department_id,
        full_name=new_employee.full_name,
        position=new_employee.position,
        hired_at=new_employee.hired_at,
        created_at=new_employee.created_at,
    )


@router.get(
    "/{department_id}",
    summary="Получить подразделение с деревом",
    response_model=DepartmentResponse,
)
async def get_department(
    department_id: int,
    depth: int = Query(1, ge=1, le=5),
    include_employees: bool = Query(True),
    session: AsyncSession = Depends(get_session),
) -> DepartmentResponse:
    department = await check_department_exists(session, department_id)
    await session.refresh(department, ["children", "employees"])

    tree = await build_department_tree(department, depth)

    return DepartmentResponse(
        department=Department(
            id=tree.id,
            name=tree.name,
            parent_id=tree.parent_id,
            created_at=tree.created_at,
        ),
        children=tree.children,
        employees=tree.employees if include_employees else [],
    )


@router.patch(
    "/{department_id}",
    summary="Обновить подразделение",
    response_model=Department,
)
async def update_department(
    department_id: int,
    department_data: DepartmentUpdate,
    session: AsyncSession = Depends(get_session),
) -> Department:
    department = await check_department_exists(session, department_id)

    if department_data.name:
        await check_name_unique(
            session,
            department_data.name,
            department_data.parent_id if department_data.parent_id is not None else department.parent_id,
            exclude_id=department_id,
        )

    if department_data.parent_id is not None and department_data.parent_id:
        await check_department_exists(session, department_data.parent_id)
        await check_cycle(session, department_id, department_data.parent_id)

    for key, value in department_data.model_dump(exclude_unset=True).items():
        setattr(department, key, value)

    try:
        await session.commit()
        await session.refresh(department)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation",
        )

    return Department(
        id=department.id,
        name=department.name,
        parent_id=department.parent_id,
        created_at=department.created_at,
    )


@router.delete(
    "/{department_id}",
    summary="Удалить подразделение",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_department(
    department_id: int,
    mode: str = Query(..., pattern="^(cascade|reassign)$"),
    reassign_to_department_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_session),
) -> None:
    department = await check_department_exists(session, department_id)

    if mode == "reassign":
        if not reassign_to_department_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="reassign_to_department_id is required when mode=reassign",
            )
        await check_department_exists(session, reassign_to_department_id)

        await session.execute(
            update(EmployeeOrm)
            .where(EmployeeOrm.department_id == department_id)
            .values(department_id=reassign_to_department_id)
        )
        await session.execute(
            update(DepartmentOrm)
            .where(DepartmentOrm.parent_id == department_id)
            .values(parent_id=reassign_to_department_id)
        )
        await session.execute(
            delete(DepartmentOrm).where(DepartmentOrm.id == department_id)
        )
    else:
        await session.delete(department)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation",
        )
