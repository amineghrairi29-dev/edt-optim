"""The charter of an establishment: catalogue, colours fixed for contrast, logo, public pages."""

import io
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import (
    NewClient,
    add_member,
    assert_problem,
    imported,
    make_user,
    sign_in,
)
from tests.api.test_public import Site, site  # noqa: F401  (fixture)
from tests.api.versions_helpers import finished_run, new_draft, new_term, publish

OCEAN = {
    "primary": "#0069b4",
    "secondary": "#33AACF",
    "accent": "#F09028",
    "font_heading": "poppins-tajawal",
    "font_text": "montserrat-alexandria",
    "preset": "ocean",
}


def _png(size: tuple[int, int] = (120, 40)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", size, (0, 105, 180, 255)).save(out, format="PNG")
    return out.getvalue()


def _upload(client: TestClient, eid: str, data: bytes, name: str = "logo.png") -> Any:
    return client.put(
        f"/establishments/{eid}/branding/logo", files={"file": (name, data, "image/png")}
    )


def test_catalogue(client: TestClient) -> None:
    body = client.get("/branding/catalogue").json()
    assert [f["key"] for f in body["fonts"]] == [
        "inter-cairo",
        "reem-kufi-kufam",
        "poppins-tajawal",
        "montserrat-alexandria",
    ]
    [ocean] = body["presets"]
    assert ocean == {
        "key": "ocean",
        "label": "Océan",
        "primary": "#0069B4",
        "secondary": "#33AACF",
        "accent": "#F09028",
        "font_heading": "poppins-tajawal",
        "font_text": "montserrat-alexandria",
    }


def test_without_a_charter_the_zellige_defaults(client: TestClient) -> None:
    eid = imported(client)
    body = client.get(f"/establishments/{eid}/branding").json()
    assert body["custom"] is False
    assert (body["primary"], body["logo"], body["updated_at"]) == (None, None, None)
    assert (body["font_heading"], body["font_text"]) == ("reem-kufi-kufam", "inter-cairo")
    assert body["palette"]["night"]["primary"] == {"color": "#F2B705", "ink": "#1A1406"}
    assert body["palette"]["day"]["accent"] == {"color": "#BE3A00", "ink": "#FFFFFF"}
    assert body["palette"]["adjustments"] == []


def test_set_a_charter_its_colours_are_fixed_for_contrast(client: TestClient) -> None:
    eid = imported(client)
    saved = client.put(f"/establishments/{eid}/branding", json=OCEAN)
    assert saved.status_code == 200
    body = saved.json()
    assert body["custom"] is True and body["preset"] == "ocean"
    assert body["primary"] == "#0069B4"  # as typed, normalised
    assert body["palette"]["night"]["primary"]["color"] == "#4A9FEE"  # lightened
    assert body["palette"]["day"]["primary"]["color"] == "#0069B4"  # kept: AA on cream
    fixes = {(a["role"], a["theme"]) for a in body["palette"]["adjustments"]}
    assert ("primary", "night") in fixes and ("accent", "print") in fixes
    assert client.get(f"/establishments/{eid}/branding").json() == body

    assert client.delete(f"/establishments/{eid}/branding").status_code == 204
    assert client.get(f"/establishments/{eid}/branding").json()["custom"] is False


def test_preview_does_not_save(client: TestClient) -> None:
    eid = imported(client)
    preview = client.post(f"/establishments/{eid}/branding/preview", json=OCEAN)
    assert preview.status_code == 200
    assert preview.json()["night"]["primary"]["color"] == "#4A9FEE"
    assert client.get(f"/establishments/{eid}/branding").json()["custom"] is False


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"primary": "blue"}, "invalid_color"),
        ({"accent": "#F0902"}, "invalid_color"),
        ({"font_text": "noto-kufi-arabic"}, "unknown_font"),
        ({"preset": "nope"}, "enum"),
    ],
)
def test_invalid_charters(client: TestClient, change: dict[str, str], code: str) -> None:
    eid = imported(client)
    body = assert_problem(
        client.put(f"/establishments/{eid}/branding", json={**OCEAN, **change}), 422, "invalid-data"
    )
    assert body["errors"][0]["code"] == code


def test_readers_see_the_charter_admins_change_it(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid = imported(client)
    client.put(f"/establishments/{eid}/branding", json=OCEAN)
    _upload(client, eid, _png())
    reader = make_user(session, "reader@centre.tn")
    add_member(session, reader, eid, "reader")
    other = sign_in(new_client(), session, reader)

    assert other.get(f"/establishments/{eid}/branding").json()["custom"] is True
    assert other.get(f"/establishments/{eid}/branding/logo").status_code == 200
    for response in (
        other.put(f"/establishments/{eid}/branding", json=OCEAN),
        other.delete(f"/establishments/{eid}/branding"),
        other.post(f"/establishments/{eid}/branding/preview", json=OCEAN),
        _upload(other, eid, _png()),
        other.delete(f"/establishments/{eid}/branding/logo"),
    ):
        assert_problem(response, 403, "forbidden")


def test_logo_upload_read_and_remove(client: TestClient) -> None:
    eid = imported(client)
    base = f"/establishments/{eid}/branding/logo"
    assert assert_problem(client.get(base), 404, "not-found")["errors"][0]["code"] == "no_logo"

    uploaded = _upload(client, eid, _png())
    assert uploaded.status_code == 200
    info = uploaded.json()
    assert (info["width"], info["height"]) == (120, 40)
    logo = client.get(base)
    assert logo.headers["content-type"] == "image/png"
    assert logo.headers["content-security-policy"] == "default-src 'none'"
    assert logo.headers["x-content-type-options"] == "nosniff"
    with Image.open(io.BytesIO(logo.content)) as image:
        assert image.size == (120, 40)
    again = client.get(base, headers={"If-None-Match": logo.headers["etag"]})
    assert again.status_code == 304
    assert client.get(f"/establishments/{eid}/branding").json()["logo"] == info

    assert client.delete(base).status_code == 204
    assert_problem(client.get(base), 404, "not-found")


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            415,
            "logo_not_png",
        ),
        (b"\x89PNG\r\n\x1a\n" + b"\0" * (300 * 1024), 413, "logo_too_large"),
    ],
)
def test_logo_refused(client: TestClient, data: bytes, status: int, code: str) -> None:
    eid = imported(client)
    body = assert_problem(_upload(client, eid, data), status, "invalid-logo")
    assert body["errors"][0]["code"] == code


def test_logo_too_many_pixels(client: TestClient) -> None:
    eid = imported(client)
    body = assert_problem(_upload(client, eid, _png((1100, 20))), 422, "invalid-logo")
    assert body["errors"][0]["code"] == "logo_too_many_pixels"


def test_public_pages_carry_the_charter(site: Site) -> None:  # noqa: F811
    site.version(db.VersionStatus.PUBLISHED)
    default = site.get("/branding").json()
    assert default["custom"] is False and default["logo"] is None
    assert default["day"]["primary"]["color"] == "#BE3A00"
    assert_problem(site.get("/logo"), 404, "not-found")

    site.admin.put(f"/establishments/{site.eid}/branding", json=OCEAN)
    _upload(site.admin, site.eid, _png())
    branding = site.get("/branding")
    body = branding.json()
    assert body["custom"] is True
    assert body["day"]["secondary"]["color"] == "#007492"  # darkened for the cream
    assert (body["font_heading"], body["font_text"]) == ("poppins-tajawal", "montserrat-alexandria")
    assert set(body["logo"]) == {"sha256", "width", "height"}
    etag = {"If-None-Match": branding.headers["etag"]}
    assert site.anonymous.get(f"/public/{site.token}/branding", headers=etag).status_code == 304
    assert site.get("").json()["branding"] == body
    assert site.get("/logo").headers["content-type"] == "image/png"
    # Nothing but the day theme leaves on a public page.
    assert set(body) == {"custom", "day", "font_heading", "font_text", "logo"}


def test_a_revoked_link_hides_the_charter(site: Site) -> None:  # noqa: F811
    site.version(db.VersionStatus.PUBLISHED)
    _upload(site.admin, site.eid, _png())
    site.admin.delete(f"/establishments/{site.eid}/public-link")
    assert_problem(site.get("/branding"), 404, "not-found")
    assert_problem(site.get("/logo"), 404, "not-found")


def test_printed_documents_carry_the_charter(
    client: TestClient, session: Session, exports_sent: list[tuple[uuid.UUID, dict[str, Any]]]
) -> None:
    eid = imported(client)
    client.post(f"/establishments/{eid}/public-link")
    run = finished_run(client, session, eid)
    publish(
        client, eid, new_draft(client, eid, run_id=run, term_id=new_term(client, eid))["id"], None
    )

    client.post(f"/establishments/{eid}/public-link/qr-codes", json={})
    [(_, plain)] = exports_sent
    assert plain["qr"]["branding"]["custom"] is False

    client.put(f"/establishments/{eid}/branding", json=OCEAN)
    _upload(client, eid, _png())
    client.post(f"/establishments/{eid}/public-link/qr-codes", json={})
    branded = exports_sent[-1][1]["qr"]["branding"]
    assert branded["custom"] is True
    assert branded["tokens"]["accent"]["color"] == "#9C5700"  # the print theme
    assert branded["logo"].startswith("data:image/png;base64,")

    pdf = client.post(
        f"/establishments/{eid}/solves/{run}/exports",
        json={"format": "pdf", "view": "group", "locale": "fr"},
    )
    assert pdf.status_code == 202, pdf.text
    assert exports_sent[-1][1]["branding"]["font_text"] == "montserrat-alexandria"
