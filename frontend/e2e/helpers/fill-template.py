"""Fill the downloaded Excel template as a user would (end-to-end helper).

    python fill-template.py TEMPLATE OUTPUT [--error] [--fortnightly]

Values are typed the way people type them: 8h30, Arabic or abbreviated days, a lower-case
reference, a room kind with spaces. With --error, one capacity is not a number. With
--fortnightly, C1 is held once a week plus once every other week (1+Q) and C2 is given as
a semester volume (42 h in double sessions: once a week by the default rhythm table).
"""

import sys

from openpyxl import load_workbook

source, target = sys.argv[1], sys.argv[2]
with_error = "--error" in sys.argv[3:]
fortnightly = "--fortnightly" in sys.argv[3:]
# C2: a weekly rhythm, or a semester volume.
c2_rhythm, c2_volume = (None, "42") if fortnightly else (1, None)

wb = load_workbook(source)
rows = {
    "Grille": [
        ("8h30", "10h", "Oui", None, "Lundi"),
        ("10h15", "11h45", None, None, "Mardi"),
        ("13:00", "14:30", "oui", None, "الأربعاء"),
    ],
    "Enseignants": [("T1", "Mme Ben Salah"), ("T2", "M. Trabelsi")],
    "Salles": [
        ("S1", "Salle 1", "trente" if with_error else 30, "standard"),
        ("LAB", "Labo info", 24, "Labo Info"),
    ],
    "Sections": [("L1", "1re année")],
    "Groupes": [("G1", "1re année A", "L1", 24)],
    "Matières": [("MATH", "Mathématiques", None), ("INFO", "Informatique", "labo_info")],
    # id, section, group, subgroup, subject, teacher, rhythm, volume (h), duration
    "Cours": [
        ("C1", None, "G1", None, "MATH", "t1", "1+Q" if fortnightly else 2, None, 1),
        ("C2", None, "G1", None, "INFO", "T2", c2_rhythm, c2_volume, 2),
    ],
    "Indisponibilités et vœux": [
        ("Enseignant", "T1", "Mercredi", None, "Indisponible"),
        ("Enseignant", "T2", "lun", "8h30", "À éviter"),
    ],
}
for sheet, values in rows.items():
    for row in values:
        wb[sheet].append(list(row))  # after the example row: data starts on row 3
wb.save(target)
