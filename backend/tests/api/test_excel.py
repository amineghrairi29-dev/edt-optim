from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.excel import layout
from app.excel.upload import MAX_BYTES
from app.excel.writer import XLSX_MEDIA_TYPE
from solver.models import Instance
from tests.api.conftest import assert_problem, imported, new_establishment, sample
from tests.xlsx import edit


def _preview(client: TestClient, eid: str, content: bytes, name: str = "donnees.xlsx") -> Any:
    return client.post(
        f"/establishments/{eid}/excel/preview",
        files={"file": (name, content, XLSX_MEDIA_TYPE)},
    )


def test_template_download(client: TestClient) -> None:
    response = client.get("/excel/template")

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MEDIA_TYPE
    assert 'filename="modele-edt-optim.xlsx"' in response.headers["content-disposition"]
    assert response.content.startswith(b"PK\x03\x04")


@pytest.mark.parametrize("name", ["mini.json", "m.json"])
def test_export_preview_import_gives_the_same_instance(client: TestClient, name: str) -> None:
    source = imported(client, name)
    workbook = client.get(f"/establishments/{source}/export.xlsx")
    assert workbook.status_code == 200
    assert workbook.headers["content-type"] == XLSX_MEDIA_TYPE

    target = new_establishment(client, "Copie")
    preview = _preview(client, target, workbook.content)

    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["valid"] is True and body["errors"] == [] and body["warnings"] == []
    assert body["counts"]["teachers"] == len(sample(name)["teachers"])
    # Nothing written by the preview.
    assert client.get(f"/establishments/{target}/teachers").json() == []

    imported_ = client.post(f"/establishments/{target}/import", json=body["instance"])
    assert imported_.status_code == 200, imported_.text
    exported = client.get(f"/establishments/{target}/export").json()
    assert Instance.model_validate(exported) == Instance.model_validate(sample(name))


def test_export_of_incomplete_data(client: TestClient) -> None:
    eid = new_establishment(client)
    client.post(f"/establishments/{eid}/teachers", json={"id": "T1", "name": "Mme Ben Salah"})

    workbook = client.get(f"/establishments/{eid}/export.xlsx")
    assert workbook.status_code == 200

    body = _preview(client, eid, workbook.content).json()
    assert body["valid"] is False
    assert body["counts"]["teachers"] == 1
    assert {e["sheet"] for e in body["errors"]} == {layout.GRID.name, layout.ROOMS.name}


def test_preview_reports_located_errors_and_warnings(client: TestClient) -> None:
    source = imported(client, "mini.json")
    content = client.get(f"/establishments/{source}/export.xlsx").content
    content = edit(content, layout.ROOMS.name, {"C3": "trente"})
    content = edit(content, layout.LESSONS.name, {"F3": "t1"})

    body = _preview(client, source, content).json()

    assert body["valid"] is False
    assert body["instance"] is None
    assert body["errors"] == [
        {
            "code": "excel_invalid_number",
            "message": "whole number expected, got 'trente'",
            "sheet": "Salles",
            "row": 3,
            "column": "C",
            "header": "Capacité",
            "value": "trente",
            "fixed": None,
            "entity": None,
            "id": None,
        }
    ]
    assert [(w["code"], w["value"], w["fixed"]) for w in body["warnings"]] == [
        ("excel_reference_case", "t1", "T1")
    ]


def test_preview_into_an_establishment_with_data_then_replace(client: TestClient) -> None:
    eid = imported(client, "mini.json")
    content = client.get(f"/establishments/{eid}/export.xlsx").content
    body = _preview(client, eid, edit(content, layout.TEACHERS.name, {"B3": "Nouveau nom"})).json()

    url = f"/establishments/{eid}/import"
    assert_problem(client.post(url, json=body["instance"]), 409, "conflict")
    replaced = client.post(url, params={"replace": True}, json=body["instance"])

    assert replaced.json()["replaced"] is True
    assert client.get(f"/establishments/{eid}/teachers/T1").json()["name"] == "Nouveau nom"


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("donnees.xls", b"PK\x03\x04", 415, "excel_not_xlsx"),
        ("donnees.csv", b"id;nom", 415, "excel_not_xlsx"),
        ("faux.xlsx", b"id;nom", 415, "excel_not_xlsx"),
        ("gros.xlsx", b"PK\x03\x04" + b"\0" * MAX_BYTES, 413, "excel_too_large"),
    ],
)
def test_refused_files(
    client: TestClient, name: str, content: bytes, status: int, code: str
) -> None:
    eid = new_establishment(client)

    body = assert_problem(_preview(client, eid, content, name), status, "invalid-file")

    assert body["errors"][0]["code"] == code


def test_body_far_too_large_is_refused_before_reading(client: TestClient) -> None:
    eid = new_establishment(client)
    body = assert_problem(
        _preview(client, eid, b"\0" * (2 * MAX_BYTES), "gros.xlsx"), 413, "invalid-file"
    )
    assert body["errors"][0]["code"] == "excel_too_large"


def test_upload_without_file_or_length(client: TestClient) -> None:
    eid = new_establishment(client)
    url = f"/establishments/{eid}/excel/preview"

    body = assert_problem(client.post(url, data={"autre": "x"}), 422, "invalid-file")
    assert body["errors"][0]["code"] == "excel_no_file"

    chunked = client.post(
        url,
        content=iter([b"--x\r\n"]),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert_problem(chunked, 411, "length-required")


def test_unknown_establishment(client: TestClient) -> None:
    unknown = "00000000-0000-0000-0000-000000000000"
    assert_problem(client.get(f"/establishments/{unknown}/export.xlsx"), 404, "not-found")
    assert_problem(_preview(client, unknown, b"PK"), 404, "not-found")
