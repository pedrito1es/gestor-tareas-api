# Tests de los endpoints REST de tareas

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from aplicacion.base_de_datos import Base, get_db
from aplicacion.principal import app

# Motor de base de datos en memoria exclusivo para tests
SQLALCHEMY_DATABASE_URL = "sqlite://"

engine_test = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=engine_test
)


def override_get_db():
    """Sustituye la dependencia get_db por una sesión sobre la BD de test."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_database():
    """Crea las tablas antes de cada test y las elimina después."""
    Base.metadata.create_all(bind=engine_test)
    yield
    Base.metadata.drop_all(bind=engine_test)


@pytest.fixture()
def client():
    """TestClient con soporte de lifespan."""
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


# --- Tests de creación de tareas (POST /tasks/) ---


def test_create_task(client):
    """Crea una tarea con datos válidos y verifica la respuesta."""
    response = client.post(
        "/tasks/", json={"title": "Nueva tarea", "description": "Descripción"}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Nueva tarea"
    assert data["description"] == "Descripción"
    assert data["status"] == "pending"
    assert "id" in data
    assert "created_at" in data


def test_create_task_minimal(client):
    """Crea una tarea solo con el campo obligatorio (title)."""
    response = client.post("/tasks/", json={"title": "Solo título"})
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Solo título"
    assert data["description"] is None
    assert data["status"] == "pending"


def test_create_task_with_status(client):
    """Crea una tarea especificando un estado inicial."""
    response = client.post(
        "/tasks/", json={"title": "En progreso", "status": "in_progress"}
    )
    assert response.status_code == 201
    assert response.json()["status"] == "in_progress"


# --- Tests de listado de tareas (GET /tasks/) ---


def test_list_tasks_empty(client):
    """Lista tareas cuando la BD está vacía."""
    response = client.get("/tasks/")
    assert response.status_code == 200
    assert response.json() == []


def test_list_tasks(client):
    """Lista tareas después de crear varias."""
    client.post("/tasks/", json={"title": "Tarea 1"})
    client.post("/tasks/", json={"title": "Tarea 2"})
    response = client.get("/tasks/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


# --- Tests de obtención de tarea por ID (GET /tasks/{id}) ---


def test_get_task(client):
    """Obtiene una tarea existente por su ID."""
    create_resp = client.post("/tasks/", json={"title": "Tarea para leer"})
    task_id = create_resp.json()["id"]
    response = client.get(f"/tasks/{task_id}")
    assert response.status_code == 200
    assert response.json()["title"] == "Tarea para leer"


def test_get_task_not_found(client):
    """Devuelve 404 al intentar obtener una tarea inexistente."""
    response = client.get("/tasks/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found"


# --- Tests de actualización parcial (PATCH /tasks/{id}) ---


def test_update_task_title(client):
    """Actualiza solo el título de una tarea existente."""
    create_resp = client.post("/tasks/", json={"title": "Original"})
    task_id = create_resp.json()["id"]
    response = client.patch(f"/tasks/{task_id}", json={"title": "Modificado"})
    assert response.status_code == 200
    assert response.json()["title"] == "Modificado"


def test_update_task_status(client):
    """Actualiza el estado de una tarea existente."""
    create_resp = client.post("/tasks/", json={"title": "Tarea"})
    task_id = create_resp.json()["id"]
    response = client.patch(f"/tasks/{task_id}", json={"status": "done"})
    assert response.status_code == 200
    assert response.json()["status"] == "done"


def test_update_task_not_found(client):
    """Devuelve 404 al intentar actualizar una tarea inexistente."""
    response = client.patch("/tasks/9999", json={"title": "No existe"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found"


# --- Tests de eliminación (DELETE /tasks/{id}) ---


def test_delete_task(client):
    """Elimina una tarea existente y verifica que ya no se puede obtener."""
    create_resp = client.post("/tasks/", json={"title": "Para borrar"})
    task_id = create_resp.json()["id"]
    response = client.delete(f"/tasks/{task_id}")
    assert response.status_code == 204
    # Verificar que ya no existe
    get_resp = client.get(f"/tasks/{task_id}")
    assert get_resp.status_code == 404


def test_delete_task_not_found(client):
    """Devuelve 404 al intentar eliminar una tarea inexistente."""
    response = client.delete("/tasks/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found"


# --- Tests de validación de datos (errores 422) ---


def test_create_task_missing_title(client):
    """Devuelve 422 si no se envía el campo title."""
    response = client.post("/tasks/", json={"description": "Sin título"})
    assert response.status_code == 422
    assert "detail" in response.json()


def test_create_task_invalid_status(client):
    """Devuelve 422 si se envía un estado inválido."""
    response = client.post(
        "/tasks/", json={"title": "Test", "status": "invalid_status"}
    )
    assert response.status_code == 422
    assert "detail" in response.json()


def test_create_task_wrong_type_title(client):
    """Devuelve 422 si el title no es un string válido."""
    response = client.post("/tasks/", json={"title": None})
    assert response.status_code == 422
    assert "detail" in response.json()


def test_create_task_empty_body(client):
    """Devuelve 422 si se envía un cuerpo vacío."""
    response = client.post("/tasks/", json={})
    assert response.status_code == 422
    assert "detail" in response.json()


def test_update_task_invalid_status(client):
    """Devuelve 422 al enviar un estado inválido en la actualización."""
    create_resp = client.post("/tasks/", json={"title": "Tarea"})
    task_id = create_resp.json()["id"]
    response = client.patch(
        f"/tasks/{task_id}", json={"status": "estado_falso"}
    )
    assert response.status_code == 422
    assert "detail" in response.json()
