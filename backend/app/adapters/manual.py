"""Entrada manual: pegar la descripción del video (RF-04).

Es imprescindible, no un extra: si la lectura del enlace falla, el pipeline
sigue funcionando con el texto pegado. También es la base de las fixtures.
"""

from __future__ import annotations

from pathlib import Path

from app.domain.content import VideoMetadata


def read_text(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"no existe el archivo: {path}")
    return path.read_text(encoding="utf-8").strip()


def build_metadata(
    *,
    url: str,
    caption: str = "",
    author: str | None = None,
) -> VideoMetadata:
    return VideoMetadata(url=url, author=author, caption=caption)
