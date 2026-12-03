"""Unit tests: the API logic with an in-memory store, no database needed.

The full stack (real PostgreSQL, Nginx, containers) is tested by
scripts/smoke-test.sh in CI.
"""

import datetime

import pytest

from app import create_app


class FakeStore:
    def __init__(self, healthy=True):
        self.healthy = healthy
        self.tasks = {}
        self.next_id = 1

    def ping(self):
        if not self.healthy:
            raise ConnectionError("database is down")

    def list(self):
        return [self.tasks[k] for k in sorted(self.tasks)]

    def create(self, title):
        task = {
            "id": self.next_id,
            "title": title,
            "done": False,
            "created_at": datetime.datetime(2026, 1, 1, 12, 0, 0),
        }
        self.tasks[self.next_id] = task
        self.next_id += 1
        return task

    def update(self, task_id, done):
        task = self.tasks.get(task_id)
        if task:
            task["done"] = done
        return task

    def delete(self, task_id):
        return self.tasks.pop(task_id, None) is not None


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def client(store):
    return create_app(store).test_client()


def test_index_reports_service_and_version(client):
    data = client.get("/").get_json()
    assert data["service"] == "tasks-api"
    assert "version" in data and "hostname" in data


def test_health_is_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_ready_when_database_is_up(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.get_json()["database"] == "up"


def test_not_ready_when_database_is_down():
    client = create_app(FakeStore(healthy=False)).test_client()
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.get_json()["database"] == "down"


def test_create_list_update_delete(client):
    created = client.post("/api/tasks", json={"title": "Write Dockerfile"})
    assert created.status_code == 201
    task = created.get_json()
    assert task["title"] == "Write Dockerfile"
    assert task["done"] is False
    assert task["created_at"] == "2026-01-01T12:00:00"

    assert len(client.get("/api/tasks").get_json()) == 1

    updated = client.patch(f"/api/tasks/{task['id']}", json={"done": True})
    assert updated.status_code == 200
    assert updated.get_json()["done"] is True

    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert client.get("/api/tasks").get_json() == []


@pytest.mark.parametrize("body", [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}])
def test_create_rejects_bad_titles(client, body):
    response = client.post("/api/tasks", json=body)
    assert response.status_code == 400
    assert "title" in response.get_json()["error"]


def test_create_rejects_non_json(client):
    response = client.post("/api/tasks", data="not json", content_type="text/plain")
    assert response.status_code == 400


@pytest.mark.parametrize("body", [{}, {"done": "yes"}, {"done": 1}])
def test_update_requires_boolean_done(client, body):
    task = client.post("/api/tasks", json={"title": "t"}).get_json()
    assert client.patch(f"/api/tasks/{task['id']}", json=body).status_code == 400


def test_update_and_delete_missing_task_return_404(client):
    assert client.patch("/api/tasks/999", json={"done": True}).status_code == 404
    assert client.delete("/api/tasks/999").status_code == 404


def test_unknown_route_returns_json_404(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.get_json() == {"error": "not found"}


def test_wrong_method_returns_json_405(client):
    response = client.put("/api/tasks")
    assert response.status_code == 405
    assert response.get_json() == {"error": "method not allowed"}


def test_secret_is_read_from_file(tmp_path, monkeypatch):
    from app import read_secret

    secret = tmp_path / "db_password"
    secret.write_text("s3cret\n", encoding="utf-8")
    monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
    assert read_secret("DB_PASSWORD") == "s3cret"


def test_secret_falls_back_to_env(monkeypatch):
    from app import read_secret

    monkeypatch.delenv("DB_PASSWORD_FILE", raising=False)
    monkeypatch.setenv("DB_PASSWORD", "from-env")
    assert read_secret("DB_PASSWORD") == "from-env"
