"""Group names in the Excel import over HTTP: decisions sent, remembered, listed, forgotten."""

import json
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.excel.writer import XLSX_MEDIA_TYPE
from tests.api.conftest import (
    add_member,
    assert_problem,
    make_user,
    new_establishment,
    sign_in,
)
from tests.test_excel_naming import FIN, _data
from tests.xlsx import exported

ALIAS = {"spelling": "1fin_24", "group_id": "1Fin24"}
LECTURES = {"name": "Tronc commun", "groups": ["1Fin21", "1Fin22", "3Logi1"]}
NAMES = list(FIN)


def _preview(client: TestClient, eid: str, naming: dict[str, Any] | None = None) -> Any:
    response = client.post(
        f"/establishments/{eid}/excel/preview",
        files={"file": ("groupes.xlsx", exported(_data()), XLSX_MEDIA_TYPE)},
        data={} if naming is None else {"naming": json.dumps(naming)},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _import(client: TestClient, eid: str, preview: dict[str, Any], replace: bool = False) -> Any:
    return client.post(
        f"/establishments/{eid}/excel/import",
        params={"replace": replace},
        json={"instance": preview["instance"], "naming": preview["naming"]["applied"]},
    )


def _choices(**extra: Any) -> dict[str, Any]:
    return {
        "aliases": [ALIAS],
        "sections": [{**LECTURES, "reason": "shared_lectures"}],
        **extra,
    }


def test_decisions_are_applied_imported_and_remembered(client: TestClient) -> None:
    eid = new_establishment(client)
    first = _preview(client, eid)
    assert first["valid"] is False
    (section,) = first["naming"]["sections"]
    assert section["conflict"] is True and section["known"] is False

    refused = {"refused_sections": [NAMES]}
    chosen = _preview(client, eid, _choices(**refused))
    assert chosen["valid"] is True, chosen["errors"]
    assert chosen["naming"]["applied"]["refused_sections"] == [NAMES]
    response = _import(client, eid, chosen)
    assert response.status_code == 200, response.text
    # Tronc commun, and one section of its own for 1Fin23 and for 1Fin24.
    assert response.json()["sections"] == 3
    sections = client.get(f"/establishments/{eid}/sections").json()
    assert "Tronc commun" in {s["name"] for s in sections}

    # Next import, without choices: the decisions are applied and shown as remembered.
    second = _preview(client, eid)
    assert second["valid"] is True, second["errors"]
    assert second["naming"]["same_group"][0]["aliases"][0]["known"] is True
    (section,) = second["naming"]["sections"]
    assert section["known"] is True
    # The refused side is not proposed any more: no conflict left.
    assert section["by_names"] == [] and section["conflict"] is False
    assert second["naming"]["applied"]["aliases"] == [ALIAS]
    assert [s["name"] for s in second["naming"]["applied"]["sections"]] == ["Tronc commun"]


def test_memory_is_listed_and_forgotten(client: TestClient) -> None:
    eid = new_establishment(client)
    assert _import(client, eid, _preview(client, eid, _choices())).status_code == 200
    rows = client.get(f"/establishments/{eid}/group-aliases").json()
    assert sorted((r["kind"], r["decision"]) for r in rows) == [
        ("alias", "accepted"),
        ("section", "accepted"),
    ]
    section = next(r for r in rows if r["kind"] == "section")
    assert section["section_name"] == "Tronc commun"
    assert section["group_keys"] == ["1 fin 21", "1 fin 22", "3 logi 1"]

    assert client.delete(f"/establishments/{eid}/group-aliases/{section['id']}").status_code == 204
    assert [r["kind"] for r in client.get(f"/establishments/{eid}/group-aliases").json()] == [
        "alias"
    ]
    after = _preview(client, eid)
    assert after["naming"]["sections"][0]["known"] is False
    assert after["naming"]["applied"]["sections"] == []
    assert_problem(
        client.delete(f"/establishments/{eid}/group-aliases/{section['id']}"), 404, "not-found"
    )


def test_deciding_again_replaces_the_decision(client: TestClient) -> None:
    eid = new_establishment(client)
    assert _import(client, eid, _preview(client, eid, _choices())).status_code == 200
    # Same section refused at the next import: the row changes, the import stays valid.
    preview = _preview(client, eid, {"aliases": [ALIAS], "refused_sections": [LECTURES["groups"]]})
    assert _import(client, eid, preview, replace=True).status_code == 200
    rows = client.get(f"/establishments/{eid}/group-aliases").json()
    assert sorted((r["kind"], r["decision"]) for r in rows) == [
        ("alias", "accepted"),
        ("section", "refused"),
    ]
    assert next(r for r in rows if r["kind"] == "section")["section_name"] is None


def test_a_failed_import_remembers_nothing(client: TestClient) -> None:
    eid = new_establishment(client)
    preview = _preview(client, eid, _choices())
    assert _import(client, eid, preview).status_code == 200
    other = new_establishment(client, "Autre")
    client.post(f"/establishments/{other}/teachers", json={"id": "T9", "name": "Quelqu'un"})
    # The establishment has data and replace is false: 409, and no decision stored.
    assert_problem(_import(client, other, preview), 409, "conflict")
    assert client.get(f"/establishments/{other}/group-aliases").json() == []


def test_invalid_naming_field(client: TestClient) -> None:
    eid = new_establishment(client)
    response = client.post(
        f"/establishments/{eid}/excel/preview",
        files={"file": ("groupes.xlsx", exported(_data()), XLSX_MEDIA_TYPE)},
        data={"naming": json.dumps({"sections": [{"name": "S", "groups": ["G1"]}]})},
    )
    body = assert_problem(response, 422, "invalid-data")
    assert body["errors"][0]["code"] == "invalid_naming"


def test_memory_is_for_admins(client: TestClient, session: Session, new_client: Any) -> None:
    eid = new_establishment(client)
    reader = make_user(session, "lecteur@centre.tn")
    add_member(session, reader, eid, "reader")
    as_reader = sign_in(new_client(), session, reader)
    assert_problem(as_reader.get(f"/establishments/{eid}/group-aliases"), 403, "forbidden")
