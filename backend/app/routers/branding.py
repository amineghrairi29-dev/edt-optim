"""The charter of an establishment: colours, fonts, logo (docs/decisions.md, phase C item 4).

Members read it (the interface is drawn with it); admins change it. The colours served are
computed at read time (app.branding.palette), each fix listed for the admin to see.
"""

import base64
import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.branding.fonts import CATALOGUE, DEFAULT_HEADING, DEFAULT_TEXT, FontKey
from app.branding.logo import MAX_BYTES, MEDIA_TYPE, LogoError, check_logo
from app.branding.models import LogoInfo, PrintBranding, PublicBranding, ThemeTokens
from app.branding.palette import DEFAULT, Colors, Palette, Theme, palette
from app.branding.presets import PRESETS, PresetKey
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, coded
from app.routers.deps import CurrentUserDep, EstablishmentDep, SessionDep
from app.schemas import (
    BrandingAdjustment,
    BrandingCatalogue,
    BrandingInput,
    BrandingPalette,
    BrandingRead,
    FontPairRead,
    PresetRead,
)

router = APIRouter(tags=["branding"], responses=PROBLEM_RESPONSES)

_MAX_BODY = MAX_BYTES + 64 * 1024
_STATUS = {"logo_too_large": 413, "logo_not_png": 415}
_UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


# --- reading the charter (also for the public pages and the exports) ---------------------


def _palette(row: db.EstablishmentBranding | None) -> Palette:
    if row is None:
        return DEFAULT
    return palette(Colors(row.primary_color, row.secondary_color, row.accent_color))


def _fonts(row: db.EstablishmentBranding | None) -> tuple[FontKey, FontKey]:
    if row is None:
        return DEFAULT_HEADING, DEFAULT_TEXT
    return FontKey(row.font_heading), FontKey(row.font_text)


def _logo_info(logo: db.EstablishmentLogo | None) -> LogoInfo | None:
    if logo is None:
        return None
    return LogoInfo(sha256=logo.sha256, width=logo.width, height=logo.height)


def _palette_read(result: Palette) -> BrandingPalette:
    return BrandingPalette(
        night=ThemeTokens.of(result.themes[Theme.NIGHT]),
        day=ThemeTokens.of(result.themes[Theme.DAY]),
        print=ThemeTokens.of(result.themes[Theme.PRINT]),
        adjustments=[
            BrandingAdjustment(
                role=a.role, theme=a.theme, requested=a.requested, applied=a.applied, ratio=a.ratio
            )
            for a in result.adjustments
        ],
    )


def branding_read(session: Session, establishment_id: uuid.UUID) -> BrandingRead:
    row = session.get(db.EstablishmentBranding, establishment_id)
    heading, text = _fonts(row)
    return BrandingRead(
        custom=row is not None,
        primary=row.primary_color if row else None,
        secondary=row.secondary_color if row else None,
        accent=row.accent_color if row else None,
        font_heading=heading,
        font_text=text,
        preset=PresetKey(row.preset) if row and row.preset else None,
        palette=_palette_read(_palette(row)),
        logo=_logo_info(session.get(db.EstablishmentLogo, establishment_id)),
        updated_at=row.updated_at if row else None,
    )


def public_branding(session: Session, establishment_id: uuid.UUID) -> PublicBranding:
    row = session.get(db.EstablishmentBranding, establishment_id)
    heading, text = _fonts(row)
    return PublicBranding(
        custom=row is not None,
        day=ThemeTokens.of(_palette(row).themes[Theme.DAY]),
        font_heading=heading,
        font_text=text,
        logo=_logo_info(session.get(db.EstablishmentLogo, establishment_id)),
    )


def print_branding(session: Session, establishment_id: uuid.UUID) -> PrintBranding:
    """The charter of a PDF, logo inline: the export worker never reads the database."""
    row = session.get(db.EstablishmentBranding, establishment_id)
    logo = session.get(db.EstablishmentLogo, establishment_id)
    inline = f"data:{MEDIA_TYPE};base64,{base64.b64encode(logo.content).decode()}" if logo else None
    if row is None:
        return PrintBranding(logo=inline)
    heading, text = _fonts(row)
    return PrintBranding.of(_palette(row), heading, text, inline)


def logo_response(request: Request, logo: db.EstablishmentLogo | None) -> Response:
    """The PNG, revalidated by its fingerprint; nothing in it can run (CSP, nosniff)."""
    if logo is None:
        raise coded(404, "not-found", "Not found", "no_logo", "no logo yet")
    etag = f'"{logo.sha256[:32]}"'
    headers = {
        "ETag": etag,
        "Cache-Control": "private, no-cache",
        "Content-Security-Policy": "default-src 'none'",
        "X-Content-Type-Options": "nosniff",
    }
    if etag in {
        t.strip().removeprefix("W/") for t in request.headers.get("if-none-match", "").split(",")
    }:
        return Response(status_code=304, headers=headers)
    return Response(logo.content, media_type=MEDIA_TYPE, headers=headers)


# --- routes ------------------------------------------------------------------------------


@router.get("/branding/catalogue", summary="Fonts and ready-made charters to choose from")
def catalogue(_: CurrentUserDep) -> BrandingCatalogue:
    return BrandingCatalogue(
        fonts=[
            FontPairRead(key=p.key, label=p.label, latin=p.latin, arabic=p.arabic)
            for p in CATALOGUE.values()
        ],
        presets=[
            PresetRead(
                key=p.key,
                label=p.label,
                primary=p.primary,
                secondary=p.secondary,
                accent=p.accent,
                font_heading=p.font_heading,
                font_text=p.font_text,
            )
            for p in PRESETS.values()
        ],
    )


B = "/establishments/{establishment_id}/branding"


@router.get(B, summary="The charter: as typed, and the colours served on each theme")
def read_branding(establishment: EstablishmentDep, session: SessionDep) -> BrandingRead:
    return branding_read(session, establishment.id)


@router.put(
    B,
    summary="Set the charter (admins)",
    description="Any colour is accepted: below AA on a theme, it is served with its lightness "
    "moved (same hue); `palette.adjustments` lists every such fix.",
)
def write_branding(
    body: BrandingInput, establishment: EstablishmentDep, session: SessionDep
) -> BrandingRead:
    row = session.get(db.EstablishmentBranding, establishment.id)
    if row is None:
        row = db.EstablishmentBranding(establishment_id=establishment.id)
        session.add(row)
    row.primary_color = body.primary
    row.secondary_color = body.secondary
    row.accent_color = body.accent
    row.font_heading = body.font_heading.value
    row.font_text = body.font_text.value
    row.preset = body.preset.value if body.preset else None
    session.commit()
    return branding_read(session, establishment.id)


@router.delete(
    B, status_code=status.HTTP_204_NO_CONTENT, summary="Back to the Zellige defaults (admins)"
)
def delete_branding(establishment: EstablishmentDep, session: SessionDep) -> Response:
    row = session.get(db.EstablishmentBranding, establishment.id)
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    f"{B}/preview",
    summary="The colours a charter would be served with, without saving it (admins)",
)
def preview_branding(body: BrandingInput, establishment: EstablishmentDep) -> BrandingPalette:
    del establishment  # admins only (EstablishmentDep on POST)
    return _palette_read(palette(Colors(body.primary, body.secondary, body.accent)))


@router.get(
    f"{B}/logo",
    summary="The logo (PNG; 404 `no_logo`)",
    response_class=Response,
    responses={200: {"content": {MEDIA_TYPE: {}}}},
)
def read_logo(request: Request, establishment: EstablishmentDep, session: SessionDep) -> Response:
    return logo_response(request, session.get(db.EstablishmentLogo, establishment.id))


def _refused(error: LogoError) -> ApiError:
    status_code = _STATUS.get(error.code, 422)
    return ApiError(
        status_code,
        "invalid-logo",
        "Invalid logo",
        str(error),
        [ErrorItem(code=error.code, message=str(error))],
    )


@router.put(
    f"{B}/logo",
    summary="Upload the logo (admins): PNG, 256 KB and 1024x1024 pixels at most",
    description="Checked, then re-encoded (metadata dropped). SVG is not accepted.",
    openapi_extra=_UPLOAD_BODY,
)
async def upload_logo(
    request: Request, establishment: EstablishmentDep, session: SessionDep
) -> LogoInfo:
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise ApiError(411, "length-required", "Length required", "Content-Length is required")
    if int(length) > _MAX_BODY:
        raise _refused(LogoError("logo_too_large", f"the logo exceeds {MAX_BYTES // 1024} KB"))
    async with request.form(max_files=1, max_fields=1) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise coded(
                422, "invalid-logo", "Invalid logo", "logo_no_file", "a 'file' field is required"
            )
        content = await upload.read(MAX_BYTES + 1)
    try:
        logo = check_logo(content)
    except LogoError as error:
        raise _refused(error) from error
    row = session.get(db.EstablishmentLogo, establishment.id)
    if row is None:
        row = db.EstablishmentLogo(establishment_id=establishment.id)
        session.add(row)
    row.content = logo.content
    row.sha256 = logo.sha256
    row.width = logo.width
    row.height = logo.height
    session.commit()
    return LogoInfo(sha256=logo.sha256, width=logo.width, height=logo.height)


@router.delete(
    f"{B}/logo", status_code=status.HTTP_204_NO_CONTENT, summary="Remove the logo (admins)"
)
def delete_logo(establishment: EstablishmentDep, session: SessionDep) -> Response:
    row = session.get(db.EstablishmentLogo, establishment.id)
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
