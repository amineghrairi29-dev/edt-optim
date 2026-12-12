"""Helpers to build and edit workbooks in tests (openpyxl, in memory)."""

from collections.abc import Sequence
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook

from app.excel import layout, writer


def edit(content: bytes, sheet: str, cells: dict[str, Any]) -> bytes:
    """``content`` with some cells of one sheet changed ({"B3": value})."""
    wb = load_workbook(BytesIO(content))
    ws = wb[sheet]
    for coordinate, value in cells.items():
        ws[coordinate] = value
    return _save(wb)


def append(content: bytes, sheet: str, rows: Sequence[Sequence[Any]]) -> bytes:
    wb = load_workbook(BytesIO(content))
    for row in rows:
        wb[sheet].append(list(row))
    return _save(wb)


def remove_sheet(content: bytes, sheet: str) -> bytes:
    wb = load_workbook(BytesIO(content))
    del wb[sheet]
    return _save(wb)


def build(sheets: dict[str, Sequence[Sequence[Any]]]) -> bytes:
    """A workbook typed from scratch: {sheet title: rows (headers first)}."""
    wb = Workbook()
    default = wb.active
    assert default is not None
    wb.remove(default)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for row in rows:
            ws.append(list(row))
    return _save(wb)


def headers(spec: layout.Sheet) -> list[str]:
    return [c.header for c in spec.columns]


def data_row(spec: layout.Sheet, index: int = 0) -> int:
    """Excel row of the ``index``-th item written by the export."""
    return spec.data_row + index


def exported(data: dict[str, Any]) -> bytes:
    return writer.export(data)


def _save(wb: Workbook) -> bytes:
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
