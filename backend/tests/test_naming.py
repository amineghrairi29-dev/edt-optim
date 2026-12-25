"""Group names of an import: spellings, parts, proposals, decisions. Synthetic names only."""

import random

import pytest

from app.naming.groups import (
    Confidence,
    Decisions,
    GroupRow,
    LectureRow,
    Memory,
    Reason,
    SectionOption,
    apply,
    propose,
    signature,
)
from app.naming.names import Parts, abbreviates, key, parts, spelling
from app.naming.names import key as name_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1Fin24", "1 Fin 24"),
        (" 1  fin-24 ", "1 fin 24"),
        ("3Logi1", "3 Logi 1"),
        ("2_Agro.3", "2 Agro 3"),
        ("\u0661Fin\u0662\u0664", "1 Fin 24"),  # Arabic-Indic digits
        ("\uff11\uff26\uff49\uff4e\uff12\uff14", "1 Fin 24"),  # full-width forms
        ("Groupe du soir", "Groupe du soir"),
    ],
)
def test_spelling(raw: str, expected: str) -> None:
    assert spelling(raw) == expected


def test_key_ignores_case_accents_and_separators() -> None:
    assert key("1Fin24") == key("1 FIN-24") == key("1fin_24") == "1 fin 24"
    assert key("2 Économie 1") == key("2economie1")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1Fin24", Parts(1, "fin", "24")),
        ("3 Logi 1", Parts(3, "logi", "1")),
        ("2 Agro Tech 3", Parts(2, "agro tech", "3")),
        ("1MP Fin", Parts(1, "mp fin", None)),
        ("Groupe du soir", None),
        ("Fin 24", None),
        ("1 Fin 245", None),
    ],
)
def test_parts(raw: str, expected: Parts | None) -> None:
    assert parts(raw) == expected


def test_cohort_is_the_first_digit_of_two() -> None:
    assert Parts(1, "fin", "24").cohort == "2"
    assert Parts(3, "logi", "1").cohort is None


@pytest.mark.parametrize(
    ("short", "long", "expected"),
    [
        ("logi", "logistique", True),
        ("cmpt", "compta", True),
        ("fin", "finance", True),
        ("fi", "finance", False),  # too short
        ("agro", "logi", False),
        ("info", "finance", False),  # first letters differ
        ("fin", "fin", False),  # same length: not an abbreviation
    ],
)
def test_abbreviates(short: str, long: str, expected: bool) -> None:
    assert abbreviates(short, long) is expected


def g(gid: str, name: str | None = None, section: str | None = None) -> GroupRow:
    return GroupRow(gid, name or gid, section)


def lecture(gid: str, subject: str = "ECO", teacher: str = "ENS-001", n: int = 0) -> LectureRow:
    row = {"subject_id": subject, "teacher_id": teacher, "sessions_per_week": 1, "kind": "C"}
    return LectureRow(f"L{gid}{subject}{n}", gid, signature(row))


def test_two_spellings_in_the_groups_sheet_are_one_sure_group() -> None:
    result = propose([g("1Fin24", "1 Fin 24"), g("1FIN-24", "1 FIN 24"), g("1Fin23")])
    (same,) = result.same_group
    assert same.group_id == "1Fin24"
    (alias,) = same.aliases
    assert alias.spelling == "1FIN-24"
    assert alias.confidence is Confidence.SURE
    assert alias.in_groups_sheet


def test_an_abbreviated_track_is_only_probable() -> None:
    result = propose([g("3Logistique1", "3 Logistique 1")], references=["3Logi1"])
    (same,) = result.same_group
    assert same.aliases[0].confidence is Confidence.PROBABLE
    assert not same.aliases[0].in_groups_sheet


def test_a_different_number_or_level_is_another_group() -> None:
    assert propose([g("1Fin24"), g("1Fin23"), g("2Fin24")]).same_group == ()


def test_an_ambiguous_reference_is_not_proposed() -> None:
    groups = [g("1Finance2", "1 Finance 2"), g("1Fiscal2", "1 Fiscal 2")]
    assert propose(groups, references=["1Fi2", "1Fsc2"]).same_group[0].aliases[0].spelling == (
        "1Fsc2"
    )
    assert all(
        a.spelling != "1Fi2" for s in propose(groups, ["1Fi2"]).same_group for a in s.aliases
    )


def test_without_shared_lectures_the_names_give_the_sections() -> None:
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin11"), g("1Fin12"), g("3Logi1"), g("3Logi2")]
    result = propose(groups)
    options = [p.by_names for p in result.sections]
    assert all(p.by_lectures is None for p in result.sections)
    assert [(o[0].name, o[0].groups, o[0].reason) for o in options] == [
        ("1 Fin 2x", ("1Fin21", "1Fin22"), Reason.SAME_TRACK),
        ("1 Fin 1x", ("1Fin11", "1Fin12"), Reason.SAME_TRACK),
        ("3 Logi", ("3Logi1", "3Logi2"), Reason.SAME_TRACK),
    ]
    assert not any(p.conflict for p in result.sections)


def test_shared_lectures_give_the_sections_and_count() -> None:
    groups = [g("A1", "Groupe du matin"), g("A2", "Groupe du soir"), g("A3", "Groupe libre")]
    lectures = [lecture("A1"), lecture("A2"), lecture("A1", "DRT"), lecture("A2", "DRT")]
    (proposal,) = propose(groups, lectures=lectures).sections
    only = proposal.by_lectures
    assert only is not None and proposal.by_names == ()
    assert only.groups == ("A1", "A2")
    assert only.reason is Reason.SHARED_LECTURES
    assert only.shared == 2


def test_shared_lectures_link_groups_transitively() -> None:
    groups = [g("1Info1"), g("1Info2"), g("1Info3")]
    lectures = [
        lecture("1Info1"),
        lecture("1Info2"),
        lecture("1Info2", "DRT"),
        lecture("1Info3", "DRT"),
    ]
    (proposal,) = propose(groups, lectures=lectures).sections
    assert proposal.by_lectures is not None
    assert proposal.by_lectures.groups == ("1Info1", "1Info2", "1Info3")
    assert not proposal.conflict  # the names say the same


def test_names_and_shared_lectures_disagree_the_admin_chooses() -> None:
    """The names say 1 Fin 2x (21 to 24); the lectures join 21 and 22 with 3 Logi 1."""
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin23"), g("1Fin24"), g("3Logi1")]
    lectures = [lecture(x) for x in ("1Fin21", "1Fin22", "3Logi1")] + [
        lecture(x, "DRT") for x in ("1Fin21", "1Fin22")
    ]
    (proposal,) = propose(groups, lectures=lectures).sections
    assert proposal.conflict
    by_lectures = proposal.by_lectures
    (by_names,) = proposal.by_names  # 3 Logi 1 alone is no section
    assert by_lectures is not None
    assert by_lectures.reason is Reason.SHARED_LECTURES
    assert by_lectures.groups == ("1Fin21", "1Fin22", "3Logi1")
    assert by_lectures.shared == 2
    assert by_names.reason is Reason.SAME_TRACK
    assert by_names.groups == ("1Fin21", "1Fin22", "1Fin23", "1Fin24")
    assert by_names.name == "1 Fin 2x"


def test_refusing_one_side_of_a_conflict_keeps_the_other() -> None:
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin23"), g("1Fin24"), g("3Logi1")]
    lectures = [lecture(x) for x in ("1Fin21", "1Fin22", "3Logi1")]
    names = frozenset(name_key(x) for x in ("1Fin21", "1Fin22", "1Fin23", "1Fin24"))
    linked = frozenset(name_key(x) for x in ("1Fin21", "1Fin22", "3Logi1"))

    (proposal,) = propose(
        groups, lectures=lectures, memory=Memory(refused_sections=frozenset({names}))
    ).sections
    assert not proposal.conflict and proposal.by_names == ()
    assert proposal.by_lectures is not None

    (proposal,) = propose(
        groups, lectures=lectures, memory=Memory(refused_sections=frozenset({linked}))
    ).sections
    assert proposal.by_lectures is None and len(proposal.by_names) == 1

    both = Memory(refused_sections=frozenset({names, linked}))
    assert propose(groups, lectures=lectures, memory=both).sections == ()


def test_groups_with_a_section_are_left_alone() -> None:
    groups = [g("1Fin21", section="S1"), g("1Fin22", section="S1"), g("1Fin23")]
    assert propose(groups).sections == ()


def test_memory_marks_known_and_hides_refused() -> None:
    groups = [g("1Fin24"), g("1Fin21"), g("1Fin22")]
    memory = Memory(
        aliases={name_key("1fin-24b"): name_key("1Fin24")},
        refused_aliases=frozenset({(name_key("1FIN24"), name_key("1Fin24"))}),
        refused_sections=frozenset(
            {frozenset({name_key("1Fin21"), name_key("1Fin22"), name_key("1Fin24")})}
        ),
    )
    result = propose(groups, references=["1fin-24b", "1FIN24"], memory=memory)
    (same,) = result.same_group
    assert [(a.spelling, a.known) for a in same.aliases] == [("1fin-24b", True)]
    assert result.sections == ()


def test_proposals_do_not_depend_on_the_order_of_lectures() -> None:
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin23"), g("3Logi1")]
    lectures = [lecture(x) for x in ("1Fin21", "1Fin22", "3Logi1")]
    first = propose(groups, lectures=lectures)
    for seed in range(10):
        shuffled = lectures[:]
        random.Random(seed).shuffle(shuffled)
        assert propose(groups, lectures=shuffled) == first


def _rows() -> dict[str, list[dict[str, object]]]:
    def lesson(lid: str, gid: str, subject: str, kind: str = "C") -> dict[str, object]:
        return {
            "id": lid,
            "group_id": gid,
            "subject_id": subject,
            "teacher_id": "ENS-001",
            "kind": kind,
            "sessions_per_week": 1,
        }

    return {
        "groups": [
            {"id": "1Fin21", "name": "1 Fin 21", "size": 30, "unavailable": ["mon-1"]},
            {"id": "1FIN-21", "name": "1 FIN 21", "size": 30, "unavailable": ["tue-1"]},
            {"id": "1Fin22", "name": "1 Fin 22", "size": 28},
        ],
        "subgroups": [{"id": "1Fin21A", "group_id": "1FIN-21", "size": 15}],
        "lessons": [
            lesson("L1", "1Fin21", "ECO"),
            lesson("L2", "1Fin22", "ECO"),
            lesson("L3", "1Fin21", "DRT"),  # not shared: stays a group lesson
            lesson("L4", "1FIN-21", "ECO", kind="TD"),
        ],
    }


def test_apply_merges_aliases_and_creates_the_section() -> None:
    decisions = Decisions(
        aliases={"1FIN-21": "1Fin21"},
        sections=(SectionOption("1 Fin 2x", ("1Fin21", "1Fin22"), Reason.SHARED_LECTURES, 1),),
    )
    out = apply(_rows(), decisions)
    assert [g["id"] for g in out["groups"]] == ["1Fin21", "1Fin22"]
    assert out["groups"][0]["unavailable"] == ["mon-1", "tue-1"]
    assert out["subgroups"][0]["group_id"] == "1Fin21"
    assert out["sections"] == [{"id": "1-Fin-2x", "name": "1 Fin 2x"}]
    assert {g["section_id"] for g in out["groups"]} == {"1-Fin-2x"}
    by_id = {lesson["id"]: lesson for lesson in out["lessons"]}
    assert set(by_id) == {"L1", "L3", "L4"}  # L2 merged into L1
    assert by_id["L1"]["section_id"] == "1-Fin-2x" and "group_id" not in by_id["L1"]
    assert by_id["L3"]["group_id"] == "1Fin21"
    assert by_id["L4"]["group_id"] == "1Fin21"


def test_apply_without_decisions_changes_nothing() -> None:
    rows = _rows()
    assert apply(rows, Decisions()) == {**rows, "sections": []}


def test_apply_keeps_a_lecture_written_twice_for_one_group() -> None:
    rows = _rows()
    rows["lessons"].append({**rows["lessons"][0], "id": "L5"})
    decisions = Decisions(sections=(SectionOption("S", ("1Fin21", "1Fin22"), Reason.SAME_TRACK),))
    out = apply(rows, decisions)
    assert {lesson["id"] for lesson in out["lessons"]} >= {"L1", "L2", "L5"}


def test_names_reaching_past_the_shared_lectures_are_a_conflict_too() -> None:
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin23"), g("1Fin24")]
    lectures = [lecture("1Fin21"), lecture("1Fin22")]
    (proposal,) = propose(groups, lectures=lectures).sections
    assert proposal.conflict
    assert proposal.by_lectures is not None
    assert proposal.by_lectures.groups == ("1Fin21", "1Fin22")
    assert [o.groups for o in proposal.by_names] == [("1Fin21", "1Fin22", "1Fin23", "1Fin24")]


def test_a_section_chosen_by_names_is_remembered_in_a_conflict() -> None:
    groups = [g("1Fin21"), g("1Fin22"), g("1Fin23"), g("1Fin24")]
    lectures = [lecture("1Fin21"), lecture("1Fin22")]
    chosen = frozenset(name_key(x) for x in ("1Fin21", "1Fin22", "1Fin23", "1Fin24"))
    memory = Memory(sections={chosen: "1 Fin 2x"})
    (proposal,) = propose(groups, lectures=lectures, memory=memory).sections
    assert proposal.known and proposal.conflict
