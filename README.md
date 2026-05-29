# Intraday Backtest App

Personal web app: describe a futures (NQ/ES) intraday strategy in plain English,
have Claude translate it into a runnable strategy, backtest it through Microsoft
Qlib's lower-level `SimulatorExecutor`, and browse all runs from any device.

> **Status: Phases 1–6 built & verified.** Backend, auth, data pipeline, Qlib
> worker, Claude translation layer, React frontend, and polish are all in and
> tested end-to-end with real Databento data and real Claude calls. See
> **Known limitations** below for the documented v1 gaps.

## Architecture

```
React (Vite) ──HTTP──▶ FastAPI API ──┬─▶ Postgres (runs, conversations, results)
   browser              (native)     ├─▶ Redis  ──▶ Celery worker (Docker/Linux)
                                      │                 └─ Databento → Parquet
   Claude (sonnet-4-6) ◀── /chat ─────┘                 └─ Qlib SimulatorExecutor
```

- **API** (FastAPI) runs natively on the host; enqueues backtests to Redis.
- **Worker** runs in a Linux Docker container because `pyqlib` builds C
  extensions that don't install on native Windows. It fetches data, runs Qlib,
  and writes results.
- **Claude** turns the chat into validated params + a generated `compute_target`
  function (a target-position series — see `backend/services/strategy_lib.py`).

## Layout

```
backend/
  main.py            FastAPI app
  config.py          Pydantic settings (env / .env)
  security.py        bcrypt + JWT
  ratelimit.py       in-memory /chat limiter
  celery_app.py      Celery config (worker_max_tasks_per_child=1)
  Dockerfile         Linux worker image (pyqlib + joblib pin)
  models/            db.py, backtest_run.py
  routers/           auth.py, backtests.py (CRUD + run), chat.py (Claude)
  schemas/           Pydantic request/response models
  services/
    data_fetcher.py      Databento → Parquet (resample, RTH/ETH, cache)
    qlib_data.py         OHLCV → Qlib binary provider format
    qlib_runner.py       Qlib SimulatorExecutor + metrics
    strategy_lib.py      params → target-position series (+ stops, safe exec)
    claude_translator.py Claude chat → validated params + generated code
    job_dispatcher.py    Celery task: data → backtest → DB
  alembic/           migrations
  tests/             verify_*.py end-to-end checks (run in the worker container)
frontend/            React 18 + Vite 4 + Tailwind 3 + Recharts + Router + Axios
docker-compose.yml   postgres:15, redis:7, worker
railway.toml         API service deploy config
```

## Prerequisites

- Python 3.10+ (host, for the API) · Docker (for Postgres/Redis/worker)
- Node 16+ (for the frontend) · A Databento key and an Anthropic key in `.env`

## Setup

```powershell
# 1. Backend venv (host API) — note: do NOT install pyqlib here; it's worker-only
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

# 2. Env: copy and fill in (generate the password hash + paste it)
copy .env.example .env
python -m backend.scripts.hash_password   # -> APP_PASSWORD_HASH in .env
#   set DATABENTO_API_KEY and ANTHROPIC_API_KEY too

# 3. Infra: Postgres + Redis + build the worker image
docker compose up -d            # starts postgres, redis, worker
alembic -c backend/alembic.ini upgrade head

# 4. Run the API (host)
uvicorn backend.main:app --reload     # http://localhost:8000  (/docs)

# 5. Run the frontend
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

The worker auto-runs in the `worker` container (`docker compose up -d`). Logs:
`docker compose logs -f worker`.

## How a backtest flows

1. Frontend chat → `POST /backtests/{id}/chat` → Claude gathers params + writes a
   `compute_target` function. When ready, the run goes to `awaiting_confirmation`.
2. `POST /backtests/{id}/run` enqueues a Celery task (status → `running`).
3. Worker: Databento → Parquet → Qlib bin → `SimulatorExecutor` → metrics → DB
   (status → `done`).
4. Frontend polls `GET /backtests/{id}/status` and renders the equity curve,
   metrics, and trade log.

## Tests

Run the end-to-end checks inside the worker container (they use real Databento /
Claude calls):

```powershell
docker compose run --rm worker python -m backend.tests.verify_qlib_data    # bin encoder
docker compose run --rm worker python -m backend.tests.verify_runner       # SMA backtest
docker compose run --rm worker python -m backend.tests.verify_stops        # stop-loss
docker compose run --rm worker python -m backend.tests.verify_translator   # Claude → backtest
docker compose run --rm worker python -m backend.tests.verify_queue        # async via Celery
docker compose run --rm worker python -m backend.tests.verify_polish       # rate limit + linking
```

## Known limitations (v1)

- **Stops are bar-close, not intrabar.** Stop-loss / take-profit fire on a bar's
  close crossing the threshold (consistent with Qlib's close-price execution),
  not on an intrabar touch.
- **Long-only.** Short strategies aren't supported yet.
- **Hourly RTH bars** use exchange clock-hour boundaries, so the 09:00 hourly bar
  is dropped by the RTH filter (RTH hourly effectively starts at 10:00). Sub-hour
  resolutions align cleanly to 09:30.
- **Chat is not streamed** (the `/chat` endpoint returns the complete reply).
- **Generated-code exec** is sandboxed (denylist + restricted builtins) but not a
  hardened sandbox; acceptable for a single-user app you control.
- **Rate limiter is per-process** (in-memory); a multi-worker deploy needs Redis.

## Deployment (Railway)

`railway.toml` configures the API service. Provision Postgres + Redis plugins,
add a worker service from `backend/Dockerfile`, set all env vars as Railway
service variables, and deploy the frontend build (`frontend/dist`) to Railway or
Vercel with `VITE_API_BASE_URL` pointing at the API.
