"""The charter as served: the public pages (day theme) and the printed documents."""

from pydantic import BaseModel, Field

from app.branding.fonts import CATALOGUE, DEFAULT_HEADING, DEFAULT_TEXT, Face, FontKey, faces
from app.branding.palette import DEFAULT, Palette, Theme, Tokens


class SwatchModel(BaseModel):
    color: str = Field(examples=["#0069B4"])
    ink: str = Field(description="Text colour on it (AA)", examples=["#FFFFFF"])


class ThemeTokens(BaseModel):
    primary: SwatchModel
    secondary: SwatchModel
    accent: SwatchModel

    @classmethod
    def of(cls, tokens: Tokens) -> ThemeTokens:
        return cls(
            primary=SwatchModel(color=tokens.primary.color, ink=tokens.primary.ink),
            secondary=SwatchModel(color=tokens.secondary.color, ink=tokens.secondary.ink),
            accent=SwatchModel(color=tokens.accent.color, ink=tokens.accent.ink),
        )


class LogoInfo(BaseModel):
    sha256: str = Field(description="Fingerprint of the PNG: changes with the logo")
    width: int
    height: int


class PublicBranding(BaseModel):
    custom: bool = Field(description="false: no charter, the Zellige defaults")
    day: ThemeTokens
    font_heading: FontKey
    font_text: FontKey
    logo: LogoInfo | None


class PrintBranding(BaseModel):
    """What a PDF needs of the charter: the print colours, the fonts, the logo inline."""

    custom: bool = False
    tokens: ThemeTokens = Field(default_factory=lambda: ThemeTokens.of(DEFAULT.themes[Theme.PRINT]))
    font_heading: FontKey = DEFAULT_HEADING
    font_text: FontKey = DEFAULT_TEXT
    logo: str | None = Field(default=None, description="data:image/png;base64,...")

    @classmethod
    def of(
        cls, palette: Palette, font_heading: FontKey, font_text: FontKey, logo: str | None
    ) -> PrintBranding:
        return cls(
            custom=True,
            tokens=ThemeTokens.of(palette.themes[Theme.PRINT]),
            font_heading=font_heading,
            font_text=font_text,
            logo=logo,
        )

    @property
    def faces(self) -> tuple[Face, ...]:
        return faces(self.font_text, self.font_heading)

    @property
    def text_stack(self) -> str:
        return CATALOGUE[self.font_text].stack

    @property
    def heading_stack(self) -> str:
        return CATALOGUE[self.font_heading].stack
