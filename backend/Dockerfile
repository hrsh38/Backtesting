# Linux worker image: Celery worker + Qlib intraday backtest engine.
#
# This image exists because pyqlib builds C/Cython extensions and does not
# install on native Windows. The FastAPI API runs natively on the host; only the
# worker (which executes Qlib backtests) needs this Linux environment. Railway
# uses the same image for its worker service.
#
# Build context is the repo root:
#   docker compose build worker

FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# Toolchain for compiling pyqlib's Cython extensions.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN pip install --upgrade pip setuptools wheel

# numpy + Cython must be importable BEFORE building pyqlib (its setup.py imports
# numpy). Installing them first and disabling build isolation avoids the classic
# "No module named 'numpy'" qlib build failure. numpy is pinned <2 for qlib.
RUN pip install "numpy==1.26.4" "Cython==3.0.11"
RUN pip install --no-build-isolation "pyqlib==0.9.6"

# Remaining deps (API + data pipeline + Celery). numpy already satisfied.
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install -r /app/backend/requirements.txt

# qlib 0.9.6 relies on a joblib.Parallel internal (self._backend_args) that
# joblib>=1.3 removed -> "'ParallelExt' object has no attribute '_backend_args'".
# Pin to the last compatible joblib.
RUN pip install "joblib==1.2.0"

# App code (also bind-mounted in docker-compose for live dev reload).
COPY backend /app/backend

# Default command: run the Celery worker. One-off commands override this.
CMD ["celery", "-A", "backend.celery_app", "worker", "--loglevel=info", "--concurrency=2"]
