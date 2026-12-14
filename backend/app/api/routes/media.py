"""Servido de las fotos guardadas en disco."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.media import image_path

router = APIRouter(prefix="/media", tags=["media"])

_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


@router.get("/recipes/{filename}")
def get_recipe_image(filename: str, request: Request) -> FileResponse:
    path = image_path(request.app.state.settings, filename)
    if path is None:
        raise HTTPException(status_code=404, detail="foto no encontrada")
    return FileResponse(path, headers=_IMMUTABLE)
