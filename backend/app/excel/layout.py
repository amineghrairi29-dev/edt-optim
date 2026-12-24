"""The workbook layout: one description shared by the writer and the reader.

Row 1 holds the headers. In the template and in an export, row 2 holds an example whose
cells all start with "ex." and data starts on row 3. The reader skips such rows wherever
they are: no real value starts with "ex." (ids cannot hold a dot), and an example typed over
is read as data. Columns are found by their header, so the order may
change and extra columns are ignored.
"""

from dataclasses import dataclass, field
from typing import Any

from app.excel.values import fold, text
from solver.models import SessionKind, Weights

MAX_DATA_ROWS = 2000  # per sheet
MAX_COLUMNS = 30
FIRST_ROW = 2  # first row after the headers (the example row, when the sheet has one)
EXAMPLE_PREFIX = "ex."


@dataclass(frozen=True)
class Column:
    key: str  # field of the Instance entity (or of the reader, for the slots sheet)
    header: str
    width: int = 18
    required: bool = True  # an empty cell is an error
    note: str = ""  # comment shown on the header
    aliases: tuple[str, ...] = ()
    is_id: bool = False  # an identifier: Text cell format, so that 007 stays 007

    def matches(self, header: Any) -> bool:
        if not isinstance(header, str):
            return False
        return fold(header) in {fold(self.header), *(fold(a) for a in self.aliases)}


@dataclass(frozen=True)
class Sheet:
    name: str
    columns: tuple[Column, ...]
    example: tuple[Any, ...] = ()
    collection: str | None = None  # Instance list filled by the sheet
    entity: str | None = None  # entity name of the API errors (teacher, room...)
    optional: bool = False
    aliases: tuple[str, ...] = field(default=())

    @property
    def example_row(self) -> tuple[str | None, ...]:
        return tuple(None if v is None else f"{EXAMPLE_PREFIX} {text(v)}" for v in self.example)

    @property
    def data_row(self) -> int:
        """First row written with data (after the example row, if any)."""
        return FIRST_ROW + 1 if self.example else FIRST_ROW

    def matches(self, title: str) -> bool:
        return fold(title) in {fold(self.name), *(fold(a) for a in self.aliases)}

    def column(self, key: str) -> Column:
        return next(c for c in self.columns if c.key == key)


_ID_NOTE = "Lettres, chiffres, - et _ (sans espace). Unique dans la feuille."
_AUDIENCE_NOTE = "Public du cours : remplir une seule colonne parmi Section, Groupe et Sous-groupe."
_RHYTHM_NOTE = (
    "Séances par semaine : 2 (chaque semaine), Q (une semaine sur deux, semaine A ou B), "
    "1+Q (une chaque semaine et une une semaine sur deux)."
)
_KIND_NOTE = (
    "Type de salle : « standard » si vide. Une matière va dans une salle du même type, "
    "assez grande pour le groupe. Exemples : standard, labo_info, atelier."
)

GRID = Sheet(
    name="Grille",
    columns=(
        Column("start", "Début", 12, note="Heure de début du créneau : 8h30, 08:30 ou 8:30."),
        Column("end", "Fin", 12, note="Heure de fin du créneau."),
        Column(
            "starts_block",
            "Après une pause",
            18,
            required=False,
            note="Oui si le créneau suit une pause (déjeuner...). Une séance ne traverse "
            "jamais une pause. Vide : Non (Oui pour le premier créneau).",
        ),
        Column("_gap", "", 4, required=False),
        Column(
            "day",
            "Jours travaillés",
            20,
            note="Un jour par ligne : Lundi, Lun, الاثنين...",
            aliases=("Jours",),
        ),
    ),
    example=("08:30", "10:00", "Oui", None, "Lundi"),
    entity="grid",
)
TEACHERS = Sheet(
    name="Enseignants",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 32),
    ),
    example=("T1", "Mme Ben Salah"),
    collection="teachers",
    entity="teacher",
)
ROOMS = Sheet(
    name="Salles",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 28),
        Column("capacity", "Capacité", 12, note="Nombre de places."),
        Column("kind", "Type de salle", 18, required=False, note=_KIND_NOTE, aliases=("Type",)),
    ),
    example=("S1", "Salle 1", 30, "standard"),
    collection="rooms",
    entity="room",
)
SECTIONS = Sheet(
    name="Sections",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 32),
    ),
    example=("L1-GEST", "1re année Gestion"),
    collection="sections",
    entity="section",
    optional=True,  # absent: each group is alone in its own section
)
GROUPS = Sheet(
    name="Groupes",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 28),
        Column(
            "section_id",
            "Section",
            16,
            required=False,
            note="Identifiant d'une section (feuille Sections). Vide : le groupe forme seul "
            "sa propre section, de même identifiant.",
            is_id=True,
        ),
        Column(
            "size",
            "Effectif",
            12,
            required=False,
            note="Nombre d'élèves du groupe. Vide si le groupe est divisé en sous-groupes "
            "(son effectif est alors la somme des leurs).",
        ),
    ),
    example=("G1", "1re année Gestion G1", "L1-GEST", 24),
    collection="groups",
    entity="group",
)
SUBGROUPS = Sheet(
    name="Sous-groupes",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 24),
        Column(
            "group_id",
            "Groupe",
            16,
            note="Identifiant du groupe divisé (feuille Groupes).",
            is_id=True,
        ),
        Column("size", "Effectif", 12, note="Nombre d'élèves du sous-groupe."),
    ),
    example=("G1-A", "G1 A", "G1", 12),
    collection="subgroups",
    entity="subgroup",
    optional=True,  # absent: no group is split
    aliases=("Sous groupes", "Sousgroupes"),
)
SUBJECTS = Sheet(
    name="Matières",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column("name", "Nom", 28),
        Column(
            "room_kind", "Type de salle", 18, required=False, note=_KIND_NOTE, aliases=("Type",)
        ),
        *(
            Column(
                f"room_kinds.{kind.value}",
                f"Salle {kind.value}",
                12,
                required=False,
                note=f"Type de salle des séances {kind.value} de cette matière, avant la "
                "colonne Type de salle. Vide : Type de salle, sinon le défaut de "
                "l'établissement (feuille Types de séance).",
            )
            for kind in SessionKind
        ),
    ),
    example=("MATH", "Mathématiques", None, None, None, None, None),
    collection="subjects",
    entity="subject",
)
LESSONS = Sheet(
    name="Cours",
    columns=(
        Column("id", "Identifiant", 16, note=_ID_NOTE, aliases=("Id", "Code"), is_id=True),
        Column(
            "section_id",
            "Section",
            14,
            required=False,
            note=_AUDIENCE_NOTE + " Section : le cours réunit tous ses groupes (cours magistral).",
            is_id=True,
        ),
        Column(
            "group_id",
            "Groupe",
            14,
            required=False,
            note=_AUDIENCE_NOTE + " Groupe : feuille Groupes.",
            is_id=True,
        ),
        Column(
            "subgroup_id",
            "Sous-groupe",
            14,
            required=False,
            note=_AUDIENCE_NOTE + " Sous-groupe : feuille Sous-groupes.",
            is_id=True,
            aliases=("Sous groupe",),
        ),
        Column(
            "subject_id",
            "Matière",
            16,
            note="Identifiant d'une matière (feuille Matières).",
            is_id=True,
        ),
        Column(
            "teacher_id",
            "Enseignant",
            16,
            note="Identifiant d'un enseignant (feuille Enseignants).",
            is_id=True,
        ),
        Column(
            "rhythm",
            "Rythme",
            12,
            required=False,
            note=_RHYTHM_NOTE + " Vide si Volume (h) est rempli.",
            aliases=("Séances par semaine", "Séances", "Séances/semaine"),
        ),
        Column(
            "volume_h",
            "Volume (h)",
            12,
            required=False,
            note="Volume du semestre en heures (42, 10,5...), traduit en rythme par la "
            "feuille Rythmes. Remplir Rythme ou Volume (h), pas les deux.",
            aliases=("Volume", "Volume horaire", "Volume semestriel"),
        ),
        Column(
            "duration",
            "Durée (créneaux)",
            16,
            required=False,
            note="Nombre de créneaux consécutifs d'une séance. Vide : 1.",
            aliases=("Durée",),
        ),
        Column(
            "kind",
            "Type",
            10,
            required=False,
            note="Type de séance : C (cours magistral), TD, TP ou CI (cours intégré). Vide : TD.",
            aliases=("Type de séance",),
        ),
        Column(
            "room_kind",
            "Type de salle",
            16,
            required=False,
            note="Pour ce cours seulement, avant la matière et l'établissement. Vide : "
            "celui de la matière.",
        ),
    ),
    example=("C1", None, "G1", None, "MATH", "T1", 2, None, 1, "TD", None),
    collection="lessons",
    entity="lesson",
)

RESOURCE_TEACHER, RESOURCE_ROOM, RESOURCE_GROUP = "Enseignant", "Salle", "Groupe"
RESOURCE_SECTION, RESOURCE_SUBGROUP = "Section", "Sous-groupe"
RESOURCE_ESTABLISHMENT = "Établissement"  # a closed slot: nobody has a session there
NATURE_UNAVAILABLE, NATURE_AVOID = "Indisponible", "À éviter"

SLOTS = Sheet(
    name="Indisponibilités et vœux",
    columns=(
        Column(
            "resource",
            "Ressource",
            16,
            note="Enseignant, Salle, Section, Groupe, Sous-groupe, ou Établissement "
            "(créneau fermé : personne n'a cours).",
            aliases=("Type", "Type de ressource"),
        ),
        Column(
            "id",
            "Identifiant",
            16,
            note="Identifiant de la ressource, dans sa feuille. Vide pour Établissement.",
            aliases=("Id", "Code"),
            is_id=True,
        ),
        Column("day", "Jour", 14, note="Lundi, Lun, الاثنين..."),
        Column(
            "period",
            "Créneau",
            14,
            required=False,
            note="Heure de début du créneau (8h30) ou son numéro (1, 2...). "
            "Vide : toute la journée.",
        ),
        Column(
            "nature",
            "Nature",
            16,
            required=False,
            note="Indisponible (interdit) ou À éviter (vœu d'un enseignant). Vide : Indisponible.",
        ),
    ),
    example=(RESOURCE_TEACHER, "T1", "Samedi", "08:30", NATURE_UNAVAILABLE),
    optional=True,  # absent: no unavailable or avoided slot
    aliases=("Indisponibilités", "Disponibilités"),
)

WEIGHT_LABELS = {
    "group_gap": "Trous des groupes",
    "teacher_gap": "Trous des enseignants",
    "teacher_day": "Jours de présence des enseignants",
    "teacher_avoid": "Vœux des enseignants (créneaux à éviter)",
    "lesson_spread": "Séances d'un cours sur des jours consécutifs",
    "late_slot": "Séances sur le dernier créneau de la journée",
    "saturday": "Séances le samedi (par créneau)",
}
assert set(WEIGHT_LABELS) == set(Weights.model_fields)

WEIGHTS = Sheet(
    name="Poids",
    columns=(
        Column("criterion", "Critère", 46),
        Column(
            "weight",
            "Poids",
            10,
            required=False,
            note="Plus le poids est élevé, plus la génération évite ce défaut. 0 : ignoré. "
            "Vide : valeur par défaut.",
        ),
    ),
    entity="weights",
    optional=True,
)

SESSION_KINDS = Sheet(
    name="Types de séance",
    columns=(
        Column("kind", "Type", 10, note="C, TD, TP ou CI."),
        Column(
            "room_kind",
            "Type de salle",
            18,
            required=False,
            note="Type de salle par défaut des séances de ce type, quand ni le cours ni sa "
            "matière n'en donnent. Vide : valeur par défaut.",
        ),
    ),
    entity="session_room_kinds",
    optional=True,  # absent: C amphi, TD standard, TP lab_info, CI standard
)

RHYTHMS = Sheet(
    name="Rythmes",
    columns=(
        Column(
            "volume_h",
            "Volume (h)",
            12,
            note="Volume du semestre en heures, pour des séances d'un créneau. Une séance "
            "de 2 créneaux compte double : 84 h avec le rythme de 42 h.",
            aliases=("Volume",),
        ),
        Column("rhythm", "Rythme", 12, note=_RHYTHM_NOTE),
        Column(
            "to_confirm",
            "À confirmer",
            14,
            required=False,
            note="Oui pour une ligne calculée qui reste à confirmer par l'établissement. "
            "Vide : Non.",
        ),
    ),
    example=(42, 2, "Non"),
    entity="semester",
    optional=True,  # absent: the built-in table (7 h Q ... 63 h 3 a week)
)

SHEETS = (
    GRID,
    TEACHERS,
    ROOMS,
    SECTIONS,
    GROUPS,
    SUBGROUPS,
    SUBJECTS,
    LESSONS,
    SLOTS,
    SESSION_KINDS,
    RHYTHMS,
    WEIGHTS,
)
ENTITY_SHEETS = (TEACHERS, ROOMS, SECTIONS, GROUPS, SUBGROUPS, SUBJECTS, LESSONS)
SHEET_OF_COLLECTION = {s.collection: s for s in ENTITY_SHEETS}
SHEET_OF_ENTITY = {s.entity: s for s in (*ENTITY_SHEETS, GRID, SESSION_KINDS, RHYTHMS, WEIGHTS)}

README_TITLE = "Lisez-moi"
README = (
    "Modèle d'import EDT-Optim",
    "",
    "Une feuille par type de données. Remplissez les lignes sous les en-têtes.",
    "La ligne 2 de chaque feuille (en gris, « ex. ... ») est un exemple : elle n'est jamais "
    "importée. Saisissez vos données à partir de la ligne 3, ou remplacez l'exemple.",
    "Les listes déroulantes sont une aide : vous pouvez toujours taper la valeur à la main.",
    "Jours : Lundi, Lun, الاثنين... Heures : 8h30, 08:30 ou 8:30.",
    "Identifiants : lettres, chiffres, - et _ (sans espace). Leurs colonnes sont au format "
    "Texte : 007 reste 007. Si vous les collez d'ailleurs, gardez ce format.",
    "Les cours et les indisponibilités désignent enseignants, salles, sections, groupes et "
    "sous-groupes par leur identifiant.",
    "Publics : une section réunit des groupes (cours magistraux communs) ; un groupe peut "
    "être divisé en sous-groupes (TP). Un cours vise une section, un groupe ou un "
    "sous-groupe. Un groupe sans section forme seul sa propre section.",
    "Rythme d'un cours : 2 (chaque semaine), Q (une semaine sur deux : semaine A ou B, "
    "choisie par la génération), 1+Q. Ou bien son volume du semestre en heures, traduit "
    "par la feuille Rythmes (les lignes « À confirmer » sont calculées).",
    "Rien n'est enregistré avant la confirmation : l'aperçu signale chaque erreur avec sa "
    "feuille, sa ligne et sa colonne.",
)
