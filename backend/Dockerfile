# Backend image.
#   default target: the Celery worker (solve and/or export queues, prefork pool)
#   target "dev":   + dev dependencies and poppler-utils, code mounted at /app (PDF tests)
FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Pango (text layout, HarfBuzz shaping for Arabic) for WeasyPrint. Fonts come with the code
# (app/export/fonts): no system font is needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY solver ./solver
COPY app ./app
COPY worker ./worker
COPY nlp ./nlp
COPY bench ./bench
RUN pip install .

RUN useradd --create-home edt

FROM base AS dev
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && pip install ".[dev]"
# The mounted code (/app) wins over the installed copy.
ENV PYTHONPATH=/app
USER edt
CMD ["pytest", "-m", "pdf"]

FROM base AS worker
USER edt
# QUEUES: "celery" (solves), "nlp" (sentences for a language model), "export" (PDF and
# Excel exports), or several: "celery,nlp".
CMD ["sh", "-c", "celery -A worker.celery_app worker -Q ${QUEUES:-celery} --pool=prefork --concurrency=${WORKER_CONCURRENCY:-1} --loglevel=info"]
