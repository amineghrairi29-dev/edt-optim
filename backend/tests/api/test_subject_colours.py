"""Stored subject colours: given once, never changed by another subject, chosen by hand."""

import io
from typing import Any

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import Engine, text

from alembic import command
from app.excel.writer import XLSX_MEDIA_TYPE
from tests.api.conftest import alembic_config, assert_problem, imported, new_establishment, sample

PALETTE = ["cobalt", "terracotta", "sky", "saffron", "turquoise"]


def _colours(client: TestClient, eid: str) -> dict[str, str]:
    response = client.get(f"/establishments/{eid}/subject-colours")
    assert response.status_code == 200, response.text
    colours: dict[str, str] = response.json()
    return colours


def _subject(client: TestClient, eid: str, sid: str) -> None:
    body = {"id": sid, "name": f"Matière {sid}"}
    response = client.post(f"/establishments/{eid}/subjects", json=body)
    assert response.status_code == 201, response.text


def _choose(client: TestClient, eid: str, sid: str, colour: str) -> Any:
    return client.put(f"/establishments/{eid}/subjects/{sid}/colour", json={"colour": colour})


def test_a_new_subject_gets_the_first_free_colour(client: TestClient) -> None:
    eid = new_establishment(client)
    # Ids in reverse order: the colour follows creation, not the id.
    for sid in ["ZOO", "MATH", "ARABE"]:
        _subject(client, eid, sid)

    assert _colours(client, eid) == {"ZOO": "cobalt", "MATH": "terracotta", "ARABE": "sky"}


def test_adding_subjects_never_changes_an_existing_colour(client: TestClient) -> None:
    eid = new_establishment(client)
    seen: dict[str, str] = {}
    for i in range(13):  # beyond ten too
        _subject(client, eid, f"S{(i * 7) % 13:02d}")  # ids in no particular order
        colours = _colours(client, eid)
        assert {sid: colours[sid] for sid in seen} == seen
        seen = colours
    assert len(set(seen.values())) == 10  # the first ten never share a colour


def test_a_chosen_colour_is_kept_and_the_next_subject_avoids_it(client: TestClient) -> None:
    eid = new_establishment(client)
    _subject(client, eid, "MATH")  # cobalt
    _subject(client, eid, "FR")  # terracotta

    response = _choose(client, eid, "MATH", "sky")
    assert response.status_code == 200, response.text
    assert response.json() == {"subject_id": "MATH", "colour": "sky"}

    _subject(client, eid, "INFO")  # cobalt is free again, sky is taken
    assert _colours(client, eid) == {"MATH": "sky", "FR": "terracotta", "INFO": "cobalt"}

    # A colour already used is allowed (the screen says it is used).
    assert _choose(client, eid, "INFO", "terracotta").status_code == 200
    assert _colours(client, eid)["INFO"] == "terracotta"
    # Updating the subject itself leaves its colour alone.
    response = client.patch(f"/establishments/{eid}/subjects/FR", json={"name": "Français"})
    assert response.status_code == 200, response.text
    assert _colours(client, eid)["FR"] == "terracotta"


def test_choice_errors(client: TestClient) -> None:
    eid = imported(client)
    assert_problem(_choose(client, eid, "NOPE", "sky"), 404, "not-found")
    assert_problem(_choose(client, eid, "MATH", "fuchsia"), 422, "invalid-data")


def test_a_deleted_subject_keeps_its_colour_but_frees_it(client: TestClient) -> None:
    eid = new_establishment(client)
    for sid in ["MATH", "FR", "INFO"]:
        _subject(client, eid, sid)
    assert client.delete(f"/establishments/{eid}/subjects/FR").status_code == 204

    # Still listed (a past timetable may show FR), but no longer counted as used.
    assert _colours(client, eid)["FR"] == "terracotta"
    _subject(client, eid, "ARABE")
    assert _colours(client, eid)["ARABE"] == "terracotta"

    _subject(client, eid, "FR")  # the id comes back: a new subject, a new colour
    assert _colours(client, eid)["FR"] == "saffron"


def test_json_import_gives_colours_in_document_order(client: TestClient) -> None:
    eid = imported(client)  # mini.json: MATH, FR, INFO
    assert _colours(client, eid) == {"MATH": "cobalt", "FR": "terracotta", "INFO": "sky"}


def test_import_with_replace_keeps_existing_colours(client: TestClient) -> None:
    eid = imported(client)
    assert _choose(client, eid, "INFO", "rose").status_code == 200
    document = sample("mini.json")
    # FR leaves, ARABE and PHYS arrive; MATH and INFO come back.
    document["subjects"] = [s for s in document["subjects"] if s["id"] != "FR"] + [
        {"id": "ARABE", "name": "Arabe"},
        {"id": "PHYS", "name": "Physique"},
    ]
    document["lessons"] = [lesson for lesson in document["lessons"] if lesson["subject_id"] != "FR"]

    response = client.post(f"/establishments/{eid}/import?replace=true", json=document)
    assert response.status_code == 200, response.text

    assert _colours(client, eid) == {
        "MATH": "cobalt",  # kept
        "INFO": "rose",  # kept, a manual choice
        "FR": "terracotta",  # deleted: kept for past runs, but free again
        "ARABE": "terracotta",
        "PHYS": "sky",
    }


def test_excel_import_keeps_existing_colours(client: TestClient) -> None:
    source = imported(client)
    workbook = client.get(f"/establishments/{source}/export.xlsx").content
    book = load_workbook(io.BytesIO(workbook))
    sheet = book["Matières"]
    sheet.insert_rows(2)  # a new subject first in the sheet
    for column, value in zip("ABC", ["ARABE", "Arabe", "standard"], strict=True):
        sheet[f"{column}2"] = value
    content = io.BytesIO()
    book.save(content)

    target = new_establishment(client)
    _subject(client, target, "INFO")  # already there, cobalt
    assert _choose(client, target, "INFO", "mauve").status_code == 200
    preview = client.post(
        f"/establishments/{target}/excel/preview",
        files={"file": ("donnees.xlsx", content.getvalue(), XLSX_MEDIA_TYPE)},
    ).json()
    assert preview["valid"], preview
    response = client.post(
        f"/establishments/{target}/import?replace=true", json=preview["instance"]
    )
    assert response.status_code == 200, response.text

    # INFO keeps its colour; the new ones, in sheet order, take the free ones.
    assert _colours(client, target) == {
        "INFO": "mauve",
        "ARABE": "cobalt",
        "MATH": "terracotta",
        "FR": "sky",
    }


def test_colours_are_never_part_of_the_instance(client: TestClient) -> None:
    eid = imported(client)
    assert "colour" not in str(client.get(f"/establishments/{eid}/instance").json())
    assert "colour" not in str(client.get(f"/establishments/{eid}/export").json())


def test_colours_go_with_their_establishment(client: TestClient) -> None:
    first, second = imported(client), imported(client)
    assert _choose(client, first, "MATH", "slate").status_code == 200
    assert _colours(client, second)["MATH"] == "cobalt"
    assert client.delete(f"/establishments/{first}").status_code == 204


def test_migration_stores_the_former_colours(engine: Engine) -> None:
    """Subjects present before the migration keep the colour they had on screen."""
    config = alembic_config()
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            config.attributes["connection"] = connection
            command.downgrade(config, "7a1b668a096d")
            eid = connection.execute(
                text(
                    "INSERT INTO establishment (id, name, weights) "
                    "VALUES (gen_random_uuid(), 'Avant', '{}') RETURNING id"
                )
            ).scalar_one()
            for position, sid in enumerate(["MATH", "FR", "INFO"]):
                connection.execute(
                    text(
                        "INSERT INTO subject (establishment_id, id, position, name, room_kind) "
                        "VALUES (:e, :id, :p, :id, 'standard')"
                    ),
                    {"e": eid, "id": sid, "p": position},
                )
            command.upgrade(config, "head")
            rows = connection.execute(
                text("SELECT subject_id, colour FROM subject_colour WHERE establishment_id = :e"),
                {"e": eid},
            ).all()
        finally:
            transaction.rollback()
    # The former assignment: sorted by id, the first colours.
    assert dict(rows) == {"FR": "cobalt", "INFO": "terracotta", "MATH": "sky"}
