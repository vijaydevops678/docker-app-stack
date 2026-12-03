# 🐳 Docker App Stack: Tasks API

[![CI/CD](https://github.com/vijaydevops678/docker-app-stack/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/vijaydevops678/docker-app-stack/actions/workflows/ci-cd.yml)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Nginx](https://img.shields.io/badge/Nginx-reverse%20proxy-009639?logo=nginx&logoColor=white)

A REST API (Flask + PostgreSQL) behind Nginx, built and run the way containers should be run in production: **small multi-stage images, non-root users, read-only filesystems, secrets as files, isolated networks, health checks, resource limits and horizontal scaling**. A CI/CD pipeline lints, tests, security-scans and publishes the image to GitHub Container Registry.

## 🏗️ Architecture

```mermaid
flowchart LR
    U[Client] -->|port 8080| N["Nginx<br>non-root, read-only"]
    subgraph FE["frontend network"]
        N
        A1[Tasks API 1]
        A2[Tasks API 2]
        A3[Tasks API 3]
    end
    subgraph BE["backend network (internal, no internet)"]
        DB[(PostgreSQL 17)]
    end
    N --> A1 & A2 & A3
    A1 & A2 & A3 --> DB
    DB --- V[(pgdata volume)]
    S["secrets/db_password.txt"] -.->|mounted as a file| A1 & DB
```

- **Nginx** is the only service with a port published to the host. It load-balances across all app containers.
- **Tasks API** (Flask on Gunicorn) is on both networks: it accepts traffic from Nginx and talks to the database.
- **PostgreSQL** sits on an `internal` network: it can't be reached from the host or Nginx, and has no internet access.

## ✅ Production practices in this project

| Practice | Where | Why |
|---|---|---|
| Multi-stage build | [`app/Dockerfile`](app/Dockerfile) | Build tools and caches stay out of the final image |
| No package manager at runtime | `pip uninstall pip` in the final stage | Smaller attack surface; nothing can be installed in a running container |
| Non-root user (uid 10001) | Dockerfile `USER`, `nginx-unprivileged` | A compromised process doesn't get root |
| Read-only root filesystem | `read_only: true` + `tmpfs` | Attackers can't drop files into the container |
| All Linux capabilities dropped | `cap_drop: [ALL]`, `no-new-privileges` | Least privilege |
| Secrets as files, not env vars | `secrets:` → `/run/secrets/db_password` | Env vars leak into `docker inspect`, logs and crash reports |
| Health checks on every service | `HEALTHCHECK`, `healthcheck:` | `depends_on: service_healthy` starts things in the right order |
| Liveness vs readiness | `/health` vs `/ready` | "Process up" and "can serve traffic" are different questions (same as Kubernetes probes) |
| Isolated networks | `frontend` / `backend (internal)` | The database is unreachable from outside |
| Resource limits | `deploy.resources.limits` | One container can't starve the host |
| Graceful shutdown | Gunicorn as PID 1 (exec form), `graceful_timeout` | `docker stop` finishes in-flight requests |
| Structured JSON logs to stdout | [`app/app.py`](app/app.py) | Ready for Loki, ELK or CloudWatch |
| Persistent data | named volume `pgdata` | Data survives `docker compose down` |
| Horizontal scaling | `make scale N=3` | Nginx round-robins across all replicas |
| Pinned versions + Dependabot | `requirements.txt`, [`dependabot.yml`](.github/dependabot.yml) | Reproducible builds that still get security updates |
| Image scanning | Trivy in CI | Known vulnerabilities are caught before publishing |

## 🚀 Quick start

Requirements: Docker with the Compose plugin, `make`, `curl`.

```bash
git clone https://github.com/vijaydevops678/docker-app-stack.git
cd docker-app-stack

make up       # creates a random DB password, builds, starts, waits until healthy
make smoke    # 13 end-to-end checks through Nginx against the real database
```

Open <http://localhost:8080/api/tasks>.

| Command | What it does |
|---|---|
| `make up` | Build and start, wait for all health checks |
| `make ps` | Containers and their health |
| `make logs` | Follow logs of all services |
| `make smoke` | End-to-end tests |
| `make scale N=3` | Run 3 API containers behind Nginx |
| `make test` | Unit tests (no Docker needed) |
| `make scan` | Trivy vulnerability scan (needs `trivy` installed) |
| `make down` | Stop (data is kept) |
| `make clean` | Stop and **delete** the database volume |

## 📡 API

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Service name, version and the **container hostname** (shows load balancing) |
| `GET` | `/health` | Liveness: the process is running |
| `GET` | `/ready` | Readiness: the database is reachable (`503` if not) |
| `GET` | `/api/tasks` | List tasks |
| `POST` | `/api/tasks` | Create: `{"title": "..."}` |
| `PATCH` | `/api/tasks/<id>` | Update: `{"done": true}` |
| `DELETE` | `/api/tasks/<id>` | Delete |

```bash
curl -s localhost:8080/api/tasks
curl -s -X POST localhost:8080/api/tasks -H 'Content-Type: application/json' -d '{"title": "Learn Kubernetes"}'
curl -s -X PATCH localhost:8080/api/tasks/4 -H 'Content-Type: application/json' -d '{"done": true}'
for i in 1 2 3 4 5 6; do curl -s localhost:8080/ ; echo; done     # after make scale: different hostnames
```

## ⚙️ CI/CD pipeline

```mermaid
flowchart LR
    P[push / PR] --> L[Lint<br>hadolint · shellcheck · compose config]
    P --> T[Python<br>ruff · pytest]
    L & T --> I[Integration<br>full stack · smoke tests · security checks · restart · scale to 3]
    L & T --> S[Trivy scan<br>fail on fixable CRITICAL]
    I & S --> G[Publish to GHCR<br>main branch only]
```

The **integration** job starts the real stack on the runner and proves:
- all 13 smoke checks pass through Nginx against PostgreSQL
- the app runs as uid 10001, its filesystem is read-only, the database port isn't published and the database has no internet access
- data survives `docker compose down` / `up`
- after `make scale N=3`, all three API containers answer requests

On `main`, the image is published as `ghcr.io/vijaydevops678/tasks-api:latest` and `:sha-<commit>`:
```bash
docker pull ghcr.io/vijaydevops678/tasks-api:latest
```

## 📁 Project structure

```
.
├── app/
│   ├── app.py               # Flask API, JSON logging, PostgreSQL store
│   ├── gunicorn.conf.py     # workers, graceful shutdown, read-only friendly
│   ├── Dockerfile           # multi-stage, non-root, health check
│   ├── requirements.txt     # pinned runtime dependencies
│   └── tests/               # pytest unit tests (fake store, no DB needed)
├── db/init.sql              # schema + seed data, runs on first start
├── nginx/default.conf       # reverse proxy, security headers, load balancing
├── scripts/
│   ├── create-secrets.sh    # random DB password, never committed
│   └── smoke-test.sh        # end-to-end checks
├── docker-compose.yml       # the whole stack
├── Makefile                 # one-word commands
└── .github/                 # CI/CD workflow + Dependabot
```

## 📚 What I learned

- **`depends_on` alone doesn't wait for readiness.** With `condition: service_healthy` and a real health check it does.
- **`pg_isready` can say "ready" too early.** During first-time setup PostgreSQL runs a temporary server on a local socket only. Checking over TCP (`-h 127.0.0.1`) avoids that.
- **Secret files keep their host permissions.** Compose mounts them as-is, so the file must be readable by the container users (uid 10001 and the postgres user). Keeping the `secrets/` folder at mode `700` protects it on the host.
- **Nginx resolves upstream names at start.** After scaling, Nginx must be restarted to pick up the new containers (`make scale` does this).
- **Exec-form `CMD`** makes Gunicorn PID 1, so it receives `SIGTERM` and shuts down gracefully. Shell form would put `/bin/sh` in between.
- **Pin your CI actions.** In March 2026 attackers force-pushed most `trivy-action` tags to malware; this repo uses a release published after the incident.

## 🔧 Troubleshooting

| Problem | Check |
|---|---|
| `make up` hangs or a service is `unhealthy` | `docker compose ps`, then `docker compose logs <service>` |
| `502 Bad Gateway` | The API containers aren't healthy: `docker compose logs app` |
| `/ready` returns `503` | Database not up yet, or wrong password: `docker compose logs db` |
| Port 8080 in use | Create `.env` with `HTTP_PORT=8081` (see `.env.example`) |
| Start from a clean database | `make clean && make up` |

## 🛣️ Next steps
- [ ] HTTPS with a certificate on Nginx
- [ ] Connection pooling (`psycopg_pool`)
- [ ] Multi-architecture image (amd64 + arm64)
- [ ] Deploy the same image to Kubernetes with Helm (next project)

---
Part of my DevOps portfolio · [github.com/vijaydevops678](https://github.com/vijaydevops678)
