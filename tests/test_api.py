import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import NullPool

from src.main import app
from src.database import get_session, Base
from src.config import settings


engine = create_async_engine(settings.DB_URL, poolclass=NullPool)
TestSession = async_sessionmaker(engine, expire_on_commit=False)


async def override_get_session() -> AsyncSession:
    async with TestSession() as session:
        yield session


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@pytest_asyncio.fixture(autouse=True)
async def clean_tables():
    yield
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest_asyncio.fixture
async def client():
    app.dependency_overrides[get_session] = override_get_session
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


# ---------- departments ----------

@pytest.mark.asyncio
async def test_create_department(client: AsyncClient):
    response = await client.post(
        "/departments/",
        json={"name": "IT Department", "parent_id": None}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "IT Department"
    assert data["parent_id"] is None
    assert "id" in data


@pytest.mark.asyncio
async def test_create_department_with_parent(client: AsyncClient):
    parent = await client.post(
        "/departments/",
        json={"name": "Parent Dept", "parent_id": None}
    )
    parent_id = parent.json()["id"]

    response = await client.post(
        "/departments/",
        json={"name": "Child Dept", "parent_id": parent_id}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Child Dept"
    assert data["parent_id"] == parent_id


@pytest.mark.asyncio
async def test_create_department_duplicate_name(client: AsyncClient):
    parent = await client.post(
        "/departments/",
        json={"name": "Some Parent", "parent_id": None}
    )
    parent_id = parent.json()["id"]

    await client.post("/departments/", json={"name": "Duplicate", "parent_id": parent_id})
    response = await client.post("/departments/", json={"name": "Duplicate", "parent_id": parent_id})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_department_trims_whitespace(client: AsyncClient):
    response = await client.post(
        "/departments/",
        json={"name": "  Trimmed  ", "parent_id": None}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Trimmed"


@pytest.mark.asyncio
async def test_create_department_parent_not_found(client: AsyncClient):
    response = await client.post(
        "/departments/",
        json={"name": "Orphan", "parent_id": 99999}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_department(client: AsyncClient):
    dept = await client.post(
        "/departments/",
        json={"name": "Finance", "parent_id": None}
    )
    dept_id = dept.json()["id"]

    response = await client.get(f"/departments/{dept_id}")
    assert response.status_code == 200
    data = response.json()
    assert "department" in data
    assert data["department"]["name"] == "Finance"


@pytest.mark.asyncio
async def test_get_department_not_found(client: AsyncClient):
    response = await client.get("/departments/99999")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_department_name(client: AsyncClient):
    dept = await client.post(
        "/departments/",
        json={"name": "Old Name", "parent_id": None}
    )
    dept_id = dept.json()["id"]

    response = await client.patch(
        f"/departments/{dept_id}",
        json={"name": "New Name"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_update_department_not_found(client: AsyncClient):
    response = await client.patch("/departments/99999", json={"name": "Ghost"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_department_cycle(client: AsyncClient):
    parent = await client.post("/departments/", json={"name": "Cycle Parent", "parent_id": None})
    parent_id = parent.json()["id"]

    child = await client.post("/departments/", json={"name": "Cycle Child", "parent_id": parent_id})
    child_id = child.json()["id"]

    response = await client.patch(
        f"/departments/{parent_id}",
        json={"parent_id": child_id}
    )
    assert response.status_code in (400, 409)


@pytest.mark.asyncio
async def test_delete_department_cascade(client: AsyncClient):
    dept = await client.post(
        "/departments/",
        json={"name": "To Delete", "parent_id": None}
    )
    dept_id = dept.json()["id"]

    response = await client.delete(f"/departments/{dept_id}?mode=cascade")
    assert response.status_code == 204

    check = await client.get(f"/departments/{dept_id}")
    assert check.status_code == 404


@pytest.mark.asyncio
async def test_delete_department_not_found(client: AsyncClient):
    response = await client.delete("/departments/99999?mode=cascade")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_department_reassign(client: AsyncClient):
    source = await client.post("/departments/", json={"name": "Source Dept", "parent_id": None})
    source_id = source.json()["id"]

    target = await client.post("/departments/", json={"name": "Target Dept", "parent_id": None})
    target_id = target.json()["id"]

    await client.post(
        f"/departments/{source_id}/employees/",
        json={"full_name": "Jane Smith", "position": "Engineer", "hired_at": None}
    )

    response = await client.delete(
        f"/departments/{source_id}?mode=reassign&reassign_to_department_id={target_id}"
    )
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_delete_reassign_without_target(client: AsyncClient):
    dept = await client.post("/departments/", json={"name": "No Target", "parent_id": None})
    dept_id = dept.json()["id"]

    response = await client.delete(f"/departments/{dept_id}?mode=reassign")
    assert response.status_code == 400


# ---------- employees ----------

@pytest.mark.asyncio
async def test_create_employee(client: AsyncClient):
    dept = await client.post(
        "/departments/",
        json={"name": "HR Department", "parent_id": None}
    )
    dept_id = dept.json()["id"]

    response = await client.post(
        f"/departments/{dept_id}/employees/",
        json={"full_name": "John Doe", "position": "Manager", "hired_at": "2024-01-15"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["full_name"] == "John Doe"
    assert data["position"] == "Manager"
    assert data["department_id"] == dept_id


@pytest.mark.asyncio
async def test_create_employee_department_not_found(client: AsyncClient):
    response = await client.post(
        "/departments/99999/employees/",
        json={"full_name": "Ghost User", "position": "Nobody", "hired_at": None}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_employee_without_hired_at(client: AsyncClient):
    dept = await client.post(
        "/departments/",
        json={"name": "Legal", "parent_id": None}
    )
    dept_id = dept.json()["id"]

    response = await client.post(
        f"/departments/{dept_id}/employees/",
        json={"full_name": "Anna Lee", "position": "Lawyer", "hired_at": None}
    )
    assert response.status_code == 200
    assert response.json()["hired_at"] is None