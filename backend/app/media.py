"""Fotos de las recetas: guardado en disco y servido como /media."""

from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

from app.config import Settings

MAX_IMAGE_BYTES = 10 * 1024 * 1024
_ALLOWED_SUFFIXES = {".jpg", ".png", ".webp"}
_SAFE_ID = re.compile(r"[^a-zA-Z0-9_-]")


def _detect(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def _folder(settings: Settings) -> Path:
    folder = settings.media_dir / "recipes"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _safe_recipe_id(recipe_id: str) -> str:
    return _SAFE_ID.sub("", recipe_id)[:80] or "receta"


def save_recipe_image(settings: Settings, recipe_id: str, data: bytes) -> str:
    """Guarda la foto y devuelve su ruta pública.

    Se valida por firma binaria, no solo por el content-type que envía el
    navegador. Cada subida usa un nombre nuevo para invalidar la caché.
    """
    if not data:
        raise ValueError("la foto está vacía")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("la foto supera los 10 MB")

    suffix = _detect(data)
    if suffix is None:
        raise ValueError("formato de foto no admitido; usa JPG, PNG o WebP")

    folder = _folder(settings)
    safe_id = _safe_recipe_id(recipe_id)

    for old in folder.glob(f"{safe_id}-*"):
        if old.is_file():
            old.unlink(missing_ok=True)

    name = f"{safe_id}-{uuid4().hex[:12]}{suffix}"
    (folder / name).write_bytes(data)
    return f"/media/recipes/{name}"


def delete_recipe_images(settings: Settings, recipe_id: str) -> None:
    folder = _folder(settings)
    safe_id = _safe_recipe_id(recipe_id)
    for old in folder.glob(f"{safe_id}-*"):
        if old.is_file():
            old.unlink(missing_ok=True)


def image_path(settings: Settings, filename: str) -> Path | None:
    """Resuelve un nombre de archivo sin permitir salir de la carpeta."""
    if not filename or Path(filename).name != filename:
        return None
    if Path(filename).suffix.lower() not in _ALLOWED_SUFFIXES:
        return None
    path = _folder(settings) / filename
    return path if path.is_file() else None
