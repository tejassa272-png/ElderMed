# ElderMed

**OCR-assisted medication and inventory management for elderly care facilities.**

ElderMed brings resident records, doctor-authorized prescriptions, medication scheduling, administration documentation, inventory management and family access into a single local web application.

> Academic software demonstration. Use fictional resident records and simulated medication outcomes only. Not clinically validated or intended for real patient care.

## Features

- Four roles: administrator, doctor, caregiver and authorized family member.
- Resident profiles, allergies, medication catalogue and prescription history.
- Local prescription OCR with Tesseract and OpenCV, fuzzy catalogue matching and assisted structured field extraction.
- Doctor verification, identity mismatch warnings and prescription approval/rejection history.
- Automated IST medication scheduling with duplicate prevention.
- Electronic administration records for administered, missed, refused and withheld outcomes.
- Batch-level stock management, expiry monitoring, FEFO allocation, automatic electronic stock deductions and discrepancy reconciliation.
- Daily care dashboard, in-app notifications and per-user read tracking.
- Date-range reports, resident-wise statistics and CSV exports.
- Read-only family portal with resident-specific authorization and revocation.
- Responsive sky-blue interface, audit logging and repeatable synthetic demonstration data.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, CSS |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Recognition | Tesseract OCR, OpenCV, Pillow, RapidFuzz |
| Authentication | Argon2id, JWT, role-based authorization |
| Infrastructure | Docker Compose |
| Testing | pytest, HTTPX, SQLite test databases |

## Architecture

```mermaid
flowchart LR
    U[Staff and authorized family] --> F[React / Vite]
    F --> B[FastAPI]
    B --> DB[(PostgreSQL)]
    B --> O[Tesseract / OpenCV]
    B --> S[Scheduling and notifications]
    S --> DB
```

The frontend and API are exposed on localhost; PostgreSQL stays on the internal Docker network. Scheduling and alert generation run inside the backend process. The database uses a persistent named volume.

## Run locally

Prerequisites: Git, Docker Engine or Docker Desktop with Compose v2, Python 3 on the host for generating local secrets, and internet access for the initial image build.

```bash
git clone https://github.com/tejassa272-png/ElderMed.git
cd ElderMed
cp .env.example .env
```

For a **new** database, replace the example credentials in `.env` with locally generated values. One way to write a fresh configuration is:

```bash
python3 - <<'PY'
from pathlib import Path
import secrets
p = Path('.env')
p.write_text('POSTGRES_DB=eldermed\nPOSTGRES_USER=eldermed\nPOSTGRES_PASSWORD='+secrets.token_hex(24)+'\nJWT_SECRET='+secrets.token_hex(32)+'\n')
p.chmod(0o600)
PY
```

Do not run that configuration replacement against an existing database volume: changing the environment password does not change the existing PostgreSQL password.

```bash
docker compose config -q
docker compose build
docker compose up -d --wait db
docker compose run --rm --no-deps backend alembic upgrade head
docker compose up -d --wait
```

Choose one of the following initialization paths:

**Empty installation:** `docker compose exec backend python -m app.create_admin`

**Synthetic demonstration:** `bash scripts/reset-demo.sh` (requires explicit confirmation, backs up and deletes existing ElderMed database records, then seeds the demo; do not use on a database you need to retain). See [the demo guide](docs/demo-guide.md) for demo credentials, images and the presentation walkthrough.

| Service | URL |
|---|---|
| Web application | http://localhost:3000 |
| API documentation | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/health |

## Development and testing

```bash
docker compose ps
docker compose exec backend alembic current
docker compose exec frontend npm run build
docker compose logs -f backend
```

Expected migration head: `0006`.

Run backend tests in a disposable container with a separate SQLite database:

```bash
docker compose run --rm --no-deps \
  -e DATABASE_URL=sqlite:// \
  -v "$PWD/backend/tests:/app/tests:ro" \
  backend sh -c 'pip install "pytest>=8,<10" "httpx>=0.28,<1" && python -m pytest -q tests'
```

The Phase 16 development suite previously passed 166 backend tests. Run the suite on your own checkout to verify its current state. SQLite tests do not establish live PostgreSQL concurrency correctness or clinical safety.

## Repository layout

```text
backend/     FastAPI application, models, services, migrations and tests
frontend/    React/TypeScript application and styles
scripts/     Local demo reset helper
docs/        Database design, phase notes and demonstration guide
compose.yaml Docker Compose configuration
.env.example Example configuration (no live credentials)
```

## Security and limitations

- Use unique local credentials; never commit `.env`, tokens, database dumps or real resident data.
- Demo accounts and passwords are intentionally public test fixtures, suitable only for an isolated local demo.
- OCR output is not a medical order until explicitly reviewed. Handwriting and ambiguous prescription fields remain limited.
- Administration records document reported outcomes; they do not independently verify physical administration.
- Electronic FEFO allocation does not independently verify which physical batch was used.
- Notifications require the backend to be running. HTTPS, production-grade identity management, rate limiting and clinical validation are outside the current local demonstration scope.

`docker compose down` stops the application without deleting the database. `docker compose down -v` deletes its database volume; use only when intentionally resetting data.
