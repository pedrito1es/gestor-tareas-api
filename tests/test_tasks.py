# Tests para los endpoints REST de tareas

from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import sessionmaker

from aplicacion.base_de_datos import Base, get_db
from aplicacion.modelos import TaskStatus
from aplicacion.principal import app

# Base de datos SQLite en memoria compartida para los tests
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

# Fixture que recrea las tablas antes de cada test
import pytest


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


# --- Tests del endpoint GET /tasks/status/{status} ---

def test_list_tasks_by_status_returns_empty_list():
    response = client.get("/tasks/status/pending")
    assert response.status_code == 200
    assert response.json() == []


def test_list_tasks_by_status_filters_correctly():
    client.post("/tasks/", json={"title": "Tarea pendiente"})
    client.post("/tasks/", json={"title": "Tarea en progreso", "status": "in_progress"})
    client.post("/tasks/", json={"title": "Tarea hecha", "status": "done"})

    response = client.get("/tasks/status/pending")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Tarea pendiente"
    assert data[0]["status"] == "pending"

    response = client.get("/tasks/status/in_progress")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Tarea en progreso"

    response = client.get("/tasks/status/done")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Tarea hecha"


def test_list_tasks_by_status_multiple_results():
    client.post("/tasks/", json={"title": "Pendiente 1"})
    client.post("/tasks/", json={"title": "Pendiente 2"})
    client.post("/tasks/", json={"title": "Hecha", "status": "done"})

    response = client.get("/tasks/status/pending")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


def test_list_tasks_by_status_invalid_status():
    response = client.get("/tasks/status/invalid_status")
    assert response.status_code == 422
    assert "detail" in response.json()
