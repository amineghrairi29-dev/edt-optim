"""Checks on an uploaded file before openpyxl opens it."""

import zipfile
from io import BytesIO

MAX_BYTES = 5 * 1024 * 1024  # uploaded file
MAX_UNCOMPRESSED = 50 * 1024 * 1024  # sum of the archive's members (zip bomb)
MAX_MEMBERS = 500


class RejectedFileError(Exception):
    """A file refused as a whole (not a workbook, too large...): nothing is read."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_xlsx(message: str) -> RejectedFileError:
    return RejectedFileError(415, "excel_not_xlsx", message)


def too_large(message: str) -> RejectedFileError:
    return RejectedFileError(413, "excel_too_large", message)


def check_file(filename: str | None, content: bytes) -> None:
    """Refuse anything but a reasonably sized .xlsx workbook without macros."""
    if not filename or not filename.casefold().endswith(".xlsx"):
        raise not_xlsx("only .xlsx files are accepted")
    if len(content) > MAX_BYTES:
        raise too_large(f"the file exceeds {MAX_BYTES // (1024 * 1024)} MB")
    if not content.startswith(b"PK\x03\x04"):
        raise not_xlsx("the file is not an .xlsx workbook")
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise not_xlsx("the file is not an .xlsx workbook") from exc
    names = {m.filename.casefold() for m in members}
    if "xl/workbook.xml" not in names:
        raise not_xlsx("the file is not an .xlsx workbook")
    if any(name.endswith("vbaproject.bin") for name in names):
        raise not_xlsx("workbooks with macros are not accepted")
    if len(members) > MAX_MEMBERS:
        raise RejectedFileError(422, "excel_unreadable", "the workbook has too many parts")
    # Declared sizes: zipfile never inflates a member beyond its declared size.
    if sum(m.file_size for m in members) > MAX_UNCOMPRESSED:
        raise too_large(
            f"the workbook exceeds {MAX_UNCOMPRESSED // (1024 * 1024)} MB once uncompressed"
        )
