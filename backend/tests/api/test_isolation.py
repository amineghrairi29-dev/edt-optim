"""Two establishments with the same business ids never see or touch each other's data."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import imported


def test_same_ids_in_two_establishments_stay_separate(client: TestClient) -> None:
    a, b = imported(client), imported(client)

    client.patch(f"/establishments/{a}/teachers/T2", json={"name": "Renamed in A"})
    client.delete(f"/establishments/{a}/lessons/L6")
    client.post(f"/establishments/{b}/rooms", json={"id": "R9", "name": "B only", "capacity": 9})

    assert client.get(f"/establishments/{b}/teachers/T2").json()["name"] == "Enseignant Français"
    assert client.get(f"/establishments/{b}/lessons/L6").status_code == 200
    assert client.get(f"/establishments/{a}/rooms/R9").status_code == 404
    assert len(client.get(f"/establishments/{a}/lessons").json()) == 5
    assert len(client.get(f"/establishments/{b}/lessons").json()) == 6


def test_lesson_cannot_reference_another_establishments_teacher(client: TestClient) -> None:
    a, b = imported(client), imported(client)
    client.post(f"/establishments/{b}/teachers", json={"id": "TB", "name": "B only"})
    lesson = {
        "id": "L9",
        "group_id": "G1",
        "subject_id": "MATH",
        "teacher_id": "TB",
        "sessions_per_week": 1,
    }

    response = client.post(f"/establishments/{a}/lessons", json=lesson)

    assert response.status_code == 422
    assert response.json()["errors"][0]["code"] == "unknown_teacher"


def test_database_refuses_a_cross_establishment_reference(
    client: TestClient, session: Session
) -> None:
    a = uuid.UUID(imported(client))
    b = uuid.UUID(imported(client))
    client.post(f"/establishments/{b}/teachers", json={"id": "TB", "name": "B only"})

    session.add(
        db.Lesson(
            establishment_id=a,
            id="L9",
            position=99,
            group_id="G1",
            subject_id="MATH",
            teacher_id="TB",  # exists in B only
            sessions_per_week=1,
            duration=1,
        )
    )

    with pytest.raises(IntegrityError, match="fk_lesson_establishment_id_teacher"):
        session.flush()
