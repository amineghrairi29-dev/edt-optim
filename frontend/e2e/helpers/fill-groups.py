"""Fill the Excel template with group names written in several ways (end-to-end helper).

    python fill-groups.py TEMPLATE OUTPUT

Synthetic names only. Groups 1Fin21 to 1Fin24 and 3Logi1, without sections. The lecture
ECO (type C) is written once per group for 1Fin21, 1Fin22 and 3Logi1: the shared lectures
propose a section that the names (1 Fin 2x) do not. A lesson writes 1Fin24 as "1fin_24".
"""

import sys

from openpyxl import load_workbook

source, target = sys.argv[1], sys.argv[2]
wb = load_workbook(source)
groups = [(g, f"{g[0]} {g[1:4]} {g[4:]}", None, 30) for g in ("1Fin21", "1Fin22", "1Fin23")]
groups += [("1Fin24", "1 Fin 24", None, 30), ("3Logi1", "3 Logi 1", None, 25)]


def lesson(lid: str, group: str, subject: str, kind: str) -> tuple[object, ...]:
    # id, section, group, subgroup, subject, teacher, rhythm, volume (h), duration, type
    return (lid, None, group, None, subject, "T1", 1, None, 1, kind)


rows = {
    "Grille": [
        ("8h30", "10h", "Oui", None, "Lundi"),
        ("10h15", "11h45", None, None, "Mardi"),
        ("13:00", "14:30", "oui", None, "Mercredi"),
    ],
    "Enseignants": [("T1", "Enseignant 1"), ("T2", "Enseignant 2")],
    "Salles": [("S1", "Salle 1", 30, "standard"), ("A1", "Amphi 1", 120, "amphi")],
    "Groupes": groups,
    "Matières": [("ECO", "Économie", None), ("MATH", "Mathématiques", None)],
    "Cours": [lesson(f"ECO-{g}", g, "ECO", "C") for g in ("1Fin21", "1Fin22", "3Logi1")]
    + [lesson("TD-1Fin24", "1fin_24", "MATH", "TD")],
}
for sheet, values in rows.items():
    for row in values:
        wb[sheet].append(list(row))  # after the example row: data starts on row 3
wb.save(target)
