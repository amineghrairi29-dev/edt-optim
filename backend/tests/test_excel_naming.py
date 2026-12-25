"""Group names in the Excel import: proposals in the preview, choices and memory applied."""

import json
from typing import Any

from app.excel import layout
from app.excel.naming import AliasChoice, NamingChoices, SectionChoice
from app.excel.reader import read_workbook
from app.naming.groups import Memory, Reason
from app.naming.names import key
from tests.conftest import SAMPLES_DIR
from tests.xlsx import append, edit, exported

FIN = ("1Fin21", "1Fin22", "1Fin23", "1Fin24")


def _data() -> dict[str, Any]:
    """Synthetic groups without sections. ECO (C) is written for 1Fin21, 1Fin22 and 3Logi1:
    the lectures link them, the names say 1 Fin 2x. A lesson writes 1Fin23 as 1fin_23."""
    mini = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    groups = [{"id": g, "name": g[:1] + " " + g[1:4] + " " + g[4:], "size": 30} for g in FIN]
    groups.append({"id": "3Logi1", "name": "3 Logi 1", "size": 25})

    def lesson(lid: str, group: str, subject: str, teacher: str, kind: str) -> dict[str, Any]:
        return {
            "id": lid,
            "group_id": group,
            "subject_id": subject,
            "teacher_id": teacher,
            "kind": kind,
            "sessions_per_week": 1,
        }

    lessons = [lesson(f"ECO-{g}", g, "MATH", "T1", "C") for g in ("1Fin21", "1Fin22", "3Logi1")]
    lessons += [lesson(f"FR-{g}", g, "FR", "T2", "C") for g in ("1Fin21", "1Fin22")]
    lessons += [lesson(f"TD-{g}", g, "MATH", "T1", "TD") for g in (*FIN, "3Logi1")]
    lessons[-2]["group_id"] = "1fin_24"  # TD of 1Fin24, another spelling
    rooms = [*mini["rooms"], {"id": "AMPHI", "name": "Amphi", "capacity": 200, "kind": "amphi"}]
    return {
        **{k: mini[k] for k in ("grid", "teachers", "subjects")},
        "rooms": rooms,
        "groups": groups,
        "lessons": lessons,
    }


def test_the_preview_proposes_and_applies_nothing_by_itself() -> None:
    result = read_workbook(exported(_data()))
    (same,) = result.naming.same_group
    assert (same.group_id, [a.spelling for a in same.aliases]) == ("1Fin24", ["1fin_24"])
    (section,) = result.naming.sections
    assert section.conflict
    assert section.by_lectures is not None
    assert section.by_lectures.groups == ["1Fin21", "1Fin22", "3Logi1"]
    assert section.by_lectures.shared == 2  # ECO and FR
    assert [o.groups for o in section.by_names] == [list(FIN)]
    assert result.naming.applied == NamingChoices()
    # Not decided: the reference stays unknown.
    assert not result.valid
    assert any("1fin_24" in e.message for e in result.errors)


def test_choices_merge_the_spelling_and_make_the_section_of_the_lectures() -> None:
    choices = NamingChoices(
        aliases=[AliasChoice(spelling="1fin_24", group_id="1Fin24")],
        sections=[
            SectionChoice(
                name="Tronc commun",
                groups=["1Fin21", "1Fin22", "3Logi1"],
                reason=Reason.SHARED_LECTURES,
            )
        ],
    )
    result = read_workbook(exported(_data()), choices)
    assert result.valid, result.errors
    instance = result.instance
    assert instance is not None
    (section,) = [s for s in instance.sections if s.name == "Tronc commun"]
    members = {g.id for g in instance.groups if g.section_id == section.id}
    assert members == {"1Fin21", "1Fin22", "3Logi1"}
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    # The lecture written for each of its groups is now one lesson of the section.
    assert lessons["ECO-1Fin21"].section_id == section.id
    assert "ECO-1Fin22" not in lessons and "ECO-3Logi1" not in lessons
    # FR is shared by part of the section only: kept as written.
    assert lessons["FR-1Fin21"].group_id == "1Fin21"
    assert lessons["TD-1Fin24"].group_id == "1Fin24"
    assert result.naming.applied == choices


def test_choosing_the_names_side_instead() -> None:
    choices = NamingChoices(
        aliases=[AliasChoice(spelling="1fin_24", group_id="1Fin24")],
        sections=[SectionChoice(name="1 Fin 2x", groups=list(FIN), reason=Reason.SAME_TRACK)],
    )
    instance = read_workbook(exported(_data()), choices).instance
    assert instance is not None
    (section,) = [s for s in instance.sections if s.name == "1 Fin 2x"]
    assert {g.id for g in instance.groups if g.section_id == section.id} == set(FIN)
    # No lecture is written for all four groups: none is merged.
    assert {"ECO-1Fin21", "ECO-1Fin22"} <= {lesson.id for lesson in instance.lessons}


def test_remembered_decisions_apply_without_choices() -> None:
    memory = Memory(
        aliases={key("1fin_24"): key("1Fin24")},
        sections={frozenset(key(g) for g in FIN): "1 Fin 2x"},
    )
    result = read_workbook(exported(_data()), memory=memory)
    assert result.valid, result.errors
    assert result.naming.same_group[0].aliases[0].known
    assert result.naming.sections[0].known
    assert result.naming.applied.aliases == [AliasChoice(spelling="1fin_24", group_id="1Fin24")]
    assert [s.groups for s in result.naming.applied.sections] == [list(FIN)]
    # Explicit choices win: an empty decision applies nothing.
    assert not read_workbook(exported(_data()), NamingChoices(), memory).valid


def test_errors_stay_on_their_row_after_a_merge() -> None:
    choices = NamingChoices(
        aliases=[AliasChoice(spelling="1fin_24", group_id="1Fin24")],
        sections=[
            SectionChoice(
                name="S", groups=["1Fin21", "1Fin22", "3Logi1"], reason=Reason.SHARED_LECTURES
            )
        ],
    )
    content = exported(_data())
    # Last lesson row (TD of 3Logi1): an unknown teacher, after two merged rows.
    lessons = len(_data()["lessons"])
    broken = edit(content, "Cours", {f"F{2 + lessons}": "NOBODY"})
    result = read_workbook(broken, choices)
    (error,) = [e for e in result.errors if "NOBODY" in e.message]
    assert (error.sheet, error.row) == ("Cours", 2 + lessons)


def test_confirmed_spellings_apply_to_the_slot_sheet_too() -> None:
    """The slot sheet gets no proposals, but a confirmed spelling holds there as well: the
    same spelling, or another one of the same name."""
    content = append(
        exported(_data()),
        layout.SLOTS.name,
        [
            ("Groupe", "1fin_24", "Lundi", None, "Indisponible"),
            ("Groupe", "1-FIN-24", "Mardi", None, "Indisponible"),
        ],
    )
    # Not decided: both rows refer to an unknown group.
    unknown = [e for e in read_workbook(content).errors if e.code == "excel_unknown_resource"]
    assert [e.value for e in unknown] == ["1fin_24", "1-FIN-24"]

    choices = NamingChoices(aliases=[AliasChoice(spelling="1fin_24", group_id="1Fin24")])
    result = read_workbook(content, choices)
    assert result.valid, result.errors
    assert result.instance is not None
    (group,) = [g for g in result.instance.groups if g.id == "1Fin24"]
    assert {s.day.value for s in group.unavailable} == {"MON", "TUE"}
    said = [w for w in result.warnings if w.code == "excel_group_alias"]
    assert [(w.sheet, w.value, w.fixed) for w in said] == [
        (layout.SLOTS.name, "1fin_24", "1Fin24"),
        (layout.SLOTS.name, "1-FIN-24", "1Fin24"),
    ]
