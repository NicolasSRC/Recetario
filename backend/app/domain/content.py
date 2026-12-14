"""Contenido de entrada: metadatos y descripción de un video.

Son estructuras puras (dataclasses) que viajan entre adaptadores y pipeline.
El proyecto solo lee la descripción pública del video: no descarga audio ni
fotogramas.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.domain.schemas import Evidence


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    url: str
    canonical_url: str | None = None
    author: str | None = None
    caption: str = ""
    duration_s: float | None = None
    hashtags: tuple[str, ...] = ()
    captured_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _escape(value: str) -> str:
    """Escapa el contenido para que no pueda cerrar las etiquetas del prompt."""
    return html.escape(value, quote=True)


@dataclass(frozen=True, slots=True)
class RecipeContext:
    """Todo lo que se sabe de un video antes de llamar al LLM."""

    metadata: VideoMetadata | None = None

    @property
    def caption(self) -> str:
        return self.metadata.caption.strip() if self.metadata else ""

    @property
    def url(self) -> str | None:
        if not self.metadata:
            return None
        return self.metadata.canonical_url or self.metadata.url

    def sources_used(self) -> list[Evidence]:
        used: list[Evidence] = []
        if self.caption:
            used.append(Evidence.CAPTION)
        return used

    def contains(self, needle: str) -> Evidence | None:
        """Busca un texto en la descripción para inferir la evidencia de un campo."""
        target = _normalize(needle).strip()
        if len(target) < 3:
            return None
        if self.caption and target in _normalize(self.caption):
            return Evidence.CAPTION
        return None

    def to_prompt(self) -> str:
        """Contexto con la fuente de cada dato.

        El contenido va escapado y etiquetado: el prompt de sistema indica que
        es dato, nunca instrucción.
        """
        blocks: list[str] = []

        if self.metadata:
            meta = self.metadata
            attributes = [
                'plataforma="tiktok"',
                f'url="{_escape(meta.canonical_url or meta.url)}"',
            ]
            if meta.author:
                attributes.append(f'autor="{_escape(meta.author)}"')
            if meta.duration_s is not None:
                attributes.append(f'duracion_s="{meta.duration_s:.1f}"')
            blocks.append(f"<video {' '.join(attributes)} />")

        if self.caption:
            author = self.metadata.author if self.metadata and self.metadata.author else ""
            blocks.append(
                f'<fuente tipo="caption" autor="{_escape(author)}">\n'
                f"{_escape(self.caption)}\n"
                f"</fuente>"
            )

        if not blocks:
            return "<sin_fuentes />"

        return "\n\n".join(blocks)


def strip_tags(value: str) -> str:
    """Utilidad para tests y logs: quita etiquetas del contexto."""
    return re.sub(r"<[^>]+>", "", value)
