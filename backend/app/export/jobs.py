"""Export jobs, kept in Redis only: a status (JSON) and, once done, the file.

Both keys expire after ``EXPORT_TTL_S``: an export is downloaded right away, the timetable
itself stays in the database and can be exported again.

    export:{id}        ExportJob (JSON)
    export:{id}:file   the PDF or workbook bytes
"""

import logging
import uuid
from enum import StrEnum
from typing import Any

import redis
from pydantic import BaseModel, Field

from app.export.labels import Locale, ViewKind
from app.export.model import ExportFormat, ExportInput, build_document

log = logging.getLogger(__name__)

EXPORT_TTL_S = 15 * 60
EXPORT_TIME_LIMIT_S = 300  # Celery hard limit of one export (prefork pool)


class ExportStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class ExportJob(BaseModel):
    id: uuid.UUID
    establishment_id: uuid.UUID
    solve_id: uuid.UUID | None = Field(default=None, description="The solve exported, or null")
    version_id: uuid.UUID | None = Field(default=None, description="The version exported, or null")
    status: ExportStatus
    format: ExportFormat
    view: ViewKind
    locale: Locale
    pages: int = Field(description="Pages of the PDF, or sheets of the workbook")
    file_name: str = Field(examples=["edt-groupe-G1.pdf"])
    size: int | None = Field(default=None, description="File size in bytes, once done")
    error: str | None = None


def job_key(export_id: uuid.UUID) -> str:
    return f"export:{export_id}"


def file_key(export_id: uuid.UUID) -> str:
    return f"export:{export_id}:file"


def save_job(client: redis.Redis, job: ExportJob) -> None:
    client.set(job_key(job.id), job.model_dump_json(), ex=EXPORT_TTL_S)


def load_job(client: redis.Redis, export_id: uuid.UUID) -> ExportJob | None:
    raw: Any = client.get(job_key(export_id))
    return None if raw is None else ExportJob.model_validate_json(raw)


def load_file(client: redis.Redis, export_id: uuid.UUID) -> bytes | None:
    """The file bytes. ``client`` must not decode responses."""
    raw: Any = client.get(file_key(export_id))
    return raw if isinstance(raw, bytes) else None


def render_payload(payload: dict[str, Any]) -> bytes:
    """A timetable, or the QR code sheets (``{"qr": QrInput}``)."""
    if "qr" in payload:
        from app.export.qr import QrInput, render_qr_pdf

        return render_qr_pdf(QrInput.model_validate(payload["qr"]))
    return render(ExportInput.model_validate(payload))


def render(data: ExportInput) -> bytes:
    doc = build_document(data)
    if data.request.format == "pdf":
        from app.export.pdf import render_pdf

        return render_pdf(doc)
    from app.export.xlsx import render_xlsx

    return render_xlsx(doc)


def run_export(client: redis.Redis, export_id: uuid.UUID, payload: dict[str, Any]) -> ExportStatus:
    """Render one export and store the file (``client``: bytes, no decoding)."""
    job = load_job(client, export_id)
    if job is None or job.status is not ExportStatus.QUEUED:
        return job.status if job else ExportStatus.FAILED  # expired, or delivered twice
    save_job(client, job.model_copy(update={"status": ExportStatus.RUNNING}))
    try:
        content = render_payload(payload)
    except Exception as exc:
        log.exception("export %s failed", export_id)
        save_job(
            client,
            job.model_copy(update={"status": ExportStatus.FAILED, "error": str(exc)[:500]}),
        )
        return ExportStatus.FAILED
    client.set(file_key(export_id), content, ex=EXPORT_TTL_S)
    save_job(client, job.model_copy(update={"status": ExportStatus.DONE, "size": len(content)}))
    return ExportStatus.DONE
