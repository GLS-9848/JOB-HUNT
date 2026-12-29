# JOB HUNT

Finds jobs from permitted sources, scores each one against your resume, and tracks your applications.

## Start it on Windows

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it.
2. Double-click `start.bat`. The first start takes several minutes.
3. The app opens at http://localhost:8080. Create an account. **The first account is the administrator.**

On macOS or Linux, run `./start.sh`. To stop it, run `docker compose down` in this folder; your data is kept.

The first run writes random secrets to `.env`. Keep a private copy: without `ENCRYPTION_KEY`, stored resumes, offer letters and provider keys cannot be read.

## Connect job sources

Open **Settings, Job sources**. Himalayas, Remotive, Arbeitnow and Jobicy work straight away, but list mostly remote and European jobs. For jobs in Indian cities, add one of these:

| Source | How to connect |
| --- | --- |
| Adzuna | Register at [developer.adzuna.com](https://developer.adzuna.com/), then enter the Application ID and key |
| Jooble | Request a key at [jooble.org/api/about](https://jooble.org/api/about), then enter it |
| Greenhouse, Lever, Ashby | Add the careers page address of companies you like. No key needed |

LinkedIn, Naukri, Indeed, Foundit, Instahyre and Wellfound offer no public job search API, so the app shows them as **Not connected** and never copies pages from them. You can open a search on those sites from the app, and use **Add a job** to paste a listing and have it scored.

## Connect AI and email

Both are optional, under **Settings, AI and email** (administrator only).

- **AI**: Anthropic (default model `claude-opus-5-6`, which needs an account with 30-day data retention) or any OpenAI-compatible service, including local models. Match scores, resume reading, and basic comparisons work without AI. Cover letters, tailored summaries, interview answers and open questions need it.
- **Email**: any SMTP server. Gmail needs an [app password](https://myaccount.google.com/apppasswords).

Each person must turn on AI processing for their own account before any resume data is sent to the provider.

## How matching works

The score is calculated by fixed rules, so the same resume and job always give the same result. AI can explain a score but never changes it.

| Part | Weight |
| --- | --- |
| Technical skills | 35% |
| Experience | 25% |
| Job role | 15% |
| Education | 10% |
| Location and work preference | 10% |
| Industry experience | 5% |

90 to 100 is excellent, 75 to 89 strong, 60 to 74 moderate, and below 60 low. Listings with too little information to judge are capped at 74. Each person can change the weights in Settings.

## Put it on a server

The Docker image runs the API with the browser app (default command) and the worker (`python -m app.worker`). Before starting either, run `alembic upgrade head`. See `.env.example` for every setting.

- Serve it over HTTPS, set `APP_URL` to that address, and set `COOKIE_SECURE=true`.
- Run one or more API copies and one worker. They must share the `/data` folder and `ENCRYPTION_KEY`.
- With a managed PostgreSQL, use two roles as in `deploy/init-db.sh`. `DATABASE_URL` must not use a superuser, because superusers skip the row-level security that separates users.
- Set `ALLOW_REGISTRATION=false` once the accounts you want exist.
- Back up the database, `/data`, and `.env` together.

## Work on the code

```
backend/   FastAPI, SQLAlchemy, Alembic, worker (app/worker.py), tests
frontend/  React, TypeScript, Tailwind
deploy/    Database roles and the Windows start script
```

Needs Python 3.13, Node 24 and PostgreSQL 16. Create the roles and a `jobhunt` database as in `deploy/init-db.sh`, plus `jobhunt_test` for tests, and put `DATABASE_URL`, `MIGRATION_DATABASE_URL` and `ENCRYPTION_KEY` in `backend/.env`.

```
cd backend && pip install -r requirements-dev.txt && alembic upgrade head
uvicorn app.main:app --reload        # API on port 8000, schema at /api/openapi.json
python -m app.worker                 # daily search, reminders, email
pytest && ruff check .

cd frontend && npm ci && npm run dev # http://localhost:5173
```
