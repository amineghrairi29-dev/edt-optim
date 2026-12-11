# Backend image. Default command: the Celery worker (prefork pool).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml ./
COPY solver ./solver
COPY app ./app
COPY worker ./worker
COPY bench ./bench
RUN pip install .

RUN useradd --create-home edt
USER edt

CMD ["sh", "-c", "celery -A worker.celery_app worker --pool=prefork --concurrency=${WORKER_CONCURRENCY:-1} --loglevel=info"]
