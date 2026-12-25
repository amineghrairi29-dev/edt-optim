"""The font catalogue: every file it names is in the repository, with its licence."""

from pathlib import Path

from app.branding.fonts import CATALOGUE, DEFAULT_HEADING, DEFAULT_TEXT, FontKey, faces
from app.export.pdf import EXPORT_DIR

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "frontend" / "src" / "fonts"


def test_every_face_has_its_files_and_licence() -> None:
    for pair in CATALOGUE.values():
        for face in pair.faces:
            assert (EXPORT_DIR / "fonts" / face.file).is_file(), face.file
        for family in (pair.latin, pair.arabic):
            licence = f"OFL-{family.lower().replace(' ', '')}.txt"
            assert (EXPORT_DIR / "fonts" / licence).is_file(), licence
            assert (WEB / licence).is_file(), licence


def test_the_web_has_every_family_in_woff2() -> None:
    names = {p.name for p in WEB.glob("*.woff2")}
    for pair in CATALOGUE.values():
        for family in (pair.latin, pair.arabic):
            prefix = family.replace(" ", "")
            assert any(n.startswith(prefix) for n in names), family


def test_defaults_and_faces() -> None:
    assert (DEFAULT_TEXT, DEFAULT_HEADING) == (FontKey.INTER_CAIRO, FontKey.REEM_KUFI_KUFAM)
    declared = faces(FontKey.POPPINS_TAJAWAL, FontKey.POPPINS_TAJAWAL, FontKey.INTER_CAIRO)
    assert [f.family for f in declared].count("Poppins") == 3
    assert len(declared) == len(set(declared)) == 8
    assert CATALOGUE[FontKey.MONTSERRAT_ALEXANDRIA].stack == '"Montserrat", "Alexandria"'
