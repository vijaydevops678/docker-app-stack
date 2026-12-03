"""Tasks API: a small Flask service used to demonstrate a production-style Docker setup.

Endpoints
  GET    /                 service info (version, container hostname)
  GET    /health           liveness: the process is up
  GET    /ready            readiness: the database is reachable
  GET    /api/tasks        list tasks
  POST   /api/tasks        create a task      {"title": "..."}
  PATCH  /api/tasks/<id>   update a task      {"done": true}
  DELETE /api/tasks/<id>   delete a task

Configuration comes from environment variables (12-factor). Secrets can be
passed as files: DB_PASSWORD_FILE=/run/secrets/db_password.
"""

import json
import logging
import os
import socket
import sys
import time

from flask import Flask, g, jsonify, request

APP_VERSION = os.getenv("APP_VERSION", "dev")
MAX_TITLE = 200


class JsonFormatter(logging.Formatter):
    """One JSON object per line: easy to search in Loki, CloudWatch or ELK."""

    FIELDS = ("method", "path", "status", "duration_ms")

    def format(self, record):
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in self.FIELDS:
            if hasattr(record, field):
                entry[field] = getattr(record, field)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def setup_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())


def read_secret(name, default=None):
    """Read NAME from the file in NAME_FILE (Docker secret), else from the NAME variable."""
    path = os.getenv(f"{name}_FILE")
    if path:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    return os.getenv(name, default)


class PostgresStore:
    """Stores tasks in PostgreSQL. One short connection per request keeps the demo simple."""

    def __init__(self):
        import psycopg  # imported here so the unit tests run without a database driver
        from psycopg.conninfo import make_conninfo
        from psycopg.rows import dict_row

        self._psycopg = psycopg
        self._row_factory = dict_row
        self._conninfo = make_conninfo(
            host=os.getenv("DB_HOST", "db"),
            port=os.getenv("DB_PORT", "5432"),
            dbname=os.getenv("DB_NAME", "tasks"),
            user=os.getenv("DB_USER", "tasks"),
            password=read_secret("DB_PASSWORD", ""),
            connect_timeout=3,
            application_name="tasks-api",
        )

    def _connect(self):
        return self._psycopg.connect(self._conninfo, row_factory=self._row_factory)

    def ping(self):
        with self._connect() as conn:
            conn.execute("SELECT 1")

    def list(self):
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, title, done, created_at FROM tasks ORDER BY id"
            ).fetchall()

    def create(self, title):
        with self._connect() as conn:
            return conn.execute(
                "INSERT INTO tasks (title) VALUES (%s) RETURNING id, title, done, created_at",
                (title,),
            ).fetchone()

    def update(self, task_id, done):
        with self._connect() as conn:
            return conn.execute(
                "UPDATE tasks SET done = %s WHERE id = %s RETURNING id, title, done, created_at",
                (done, task_id),
            ).fetchone()

    def delete(self, task_id):
        with self._connect() as conn:
            return conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,)).rowcount > 0


def serialize(task):
    created = task.get("created_at")
    return {
        "id": task["id"],
        "title": task["title"],
        "done": task["done"],
        "created_at": created.isoformat() if hasattr(created, "isoformat") else created,
    }


def create_app(store=None):
    """Application factory. Tests pass in a fake store; production uses PostgreSQL."""
    setup_logging()
    app = Flask(__name__)
    app.json.sort_keys = False
    store = store or PostgresStore()
    log = logging.getLogger("tasks-api")

    @app.before_request
    def start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def log_request(response):
        if request.path != "/health":  # keep health-check noise out of the logs
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - g.start) * 1000, 1),
                },
            )
        return response

    @app.get("/")
    def index():
        return jsonify(service="tasks-api", version=APP_VERSION, hostname=socket.gethostname())

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/ready")
    def ready():
        try:
            store.ping()
        except Exception as exc:  # noqa: BLE001 - any database error means "not ready"
            log.warning("database not ready: %s", exc)
            return jsonify(status="unavailable", database="down"), 503
        return jsonify(status="ready", database="up")

    @app.get("/api/tasks")
    def list_tasks():
        return jsonify([serialize(task) for task in store.list()])

    @app.post("/api/tasks")
    def create_task():
        data = request.get_json(silent=True) or {}
        title = str(data.get("title", "")).strip()
        if not title or len(title) > MAX_TITLE:
            return jsonify(error=f"'title' is required (1-{MAX_TITLE} characters)"), 400
        return jsonify(serialize(store.create(title))), 201

    @app.patch("/api/tasks/<int:task_id>")
    def update_task(task_id):
        data = request.get_json(silent=True) or {}
        if not isinstance(data.get("done"), bool):
            return jsonify(error="'done' must be true or false"), 400
        task = store.update(task_id, data["done"])
        if task is None:
            return jsonify(error="task not found"), 404
        return jsonify(serialize(task))

    @app.delete("/api/tasks/<int:task_id>")
    def delete_task(task_id):
        if not store.delete(task_id):
            return jsonify(error="task not found"), 404
        return "", 204

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="not found"), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(error="method not allowed"), 405

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify(error="internal server error"), 500

    return app
