"""Endpoints de recetas: listar, ver, crear, editar, borrar y exportar."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.export import pdf_filename, to_jsonld, to_markdown, to_pdf
from app.api.schemas import RecipeCreate, RecipePage, RecipeUpdate
from app.db import repository
from app.domain.schemas import Evidence, Extraction, Recipe, RecipeDraft, Source, Status
from app.domain.validation import BusinessRuleError, validate_recipe
from app.media import MAX_IMAGE_BYTES, delete_recipe_images, save_recipe_image

router = APIRouter(prefix="/recipes", tags=["recipes"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", response_model=Recipe, status_code=201)
def create_recipe(payload: RecipeCreate, session: SessionDep) -> Recipe:
    draft_data = payload.model_dump(
        exclude={"source_url", "author", "image_url", "video_url"}
    )
    draft = RecipeDraft(**draft_data)

    # Una receta manual la escribe el usuario: su evidencia es el texto aportado.
    ingredients = [
        item.model_copy(update={"evidence": item.evidence or Evidence.CAPTION})
        for item in draft.ingredients
    ]
    draft = draft.model_copy(update={"ingredients": ingredients})

    source = Source(
        url=payload.source_url or f"manual://{uuid4()}",
        author=payload.author,
        platform="manual" if payload.source_url is None else "tiktok",
    )
    try:
        recipe = Recipe(
            **draft.model_dump(),
            source=source,
            extraction=Extraction(sources_used=[Evidence.CAPTION]),
            image_url=payload.image_url,
            video_url=payload.video_url or payload.source_url,
        )
        recipe = validate_recipe(recipe)
    except (BusinessRuleError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Una receta escrita a mano no la extrajo el modelo: el usuario es la
    # fuente y la aprueba al guardarla. Los trabajos de ingesta sí conservan
    # el estado `por_revisar` que calcula la validación.
    recipe.extraction.confidence = 1.0
    recipe.extraction.flags = []
    recipe.extraction.needs_review = False
    recipe.status = Status.APROBADA

    saved, created = repository.save_recipe(session, recipe, dedupe=payload.source_url is not None)
    if not created:
        raise HTTPException(status_code=409, detail="ya existe una receta para esa URL")
    return saved


@router.get("", response_model=RecipePage)
def list_recipes(
    session: SessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: Status | None = None,
    q: str | None = Query(default=None, description="Busca en título e ingredientes"),
) -> RecipePage:
    items, total = repository.list_recipes(
        session, limit=limit, offset=offset, status=status, query=q
    )
    return RecipePage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{recipe_id}", response_model=Recipe)
def get_recipe(recipe_id: str, session: SessionDep) -> Recipe:
    recipe = repository.get_recipe(session, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")
    return recipe


@router.patch("/{recipe_id}", response_model=Recipe)
def update_recipe(
    recipe_id: str, payload: RecipeUpdate, request: Request, session: SessionDep
) -> Recipe:
    patch = payload.model_dump(exclude_unset=True)
    status = patch.pop("status", None)

    if "image_url" in patch and not patch["image_url"]:
        delete_recipe_images(request.app.state.settings, recipe_id)

    try:
        updated = repository.update_recipe(session, recipe_id, patch, status=status)
    except (BusinessRuleError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")
    return updated


@router.put("/{recipe_id}/image", response_model=Recipe)
async def upload_recipe_image(
    recipe_id: str, request: Request, session: SessionDep
) -> Recipe:
    """Sube una foto (cuerpo binario) y la asocia a la receta."""
    if repository.get_recipe(session, recipe_id) is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")

    data = await request.body()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="la foto supera los 10 MB")

    try:
        image_url = save_recipe_image(request.app.state.settings, recipe_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    updated = repository.update_recipe(session, recipe_id, {"image_url": image_url})
    if updated is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")
    return updated


@router.delete("/{recipe_id}/image", response_model=Recipe)
def remove_recipe_image(
    recipe_id: str, request: Request, session: SessionDep
) -> Recipe:
    if repository.get_recipe(session, recipe_id) is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")

    delete_recipe_images(request.app.state.settings, recipe_id)
    updated = repository.update_recipe(session, recipe_id, {"image_url": None})
    if updated is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")
    return updated


@router.delete("/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: str, request: Request, session: SessionDep) -> Response:
    if not repository.delete_recipe(session, recipe_id):
        raise HTTPException(status_code=404, detail="receta no encontrada")
    delete_recipe_images(request.app.state.settings, recipe_id)
    return Response(status_code=204)


@router.get("/{recipe_id}/export")
def export_recipe(
    recipe_id: str,
    session: SessionDep,
    format: Literal["jsonld", "md", "pdf"] = "jsonld",
) -> Response:
    recipe = repository.get_recipe(session, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="receta no encontrada")

    if format == "md":
        return PlainTextResponse(to_markdown(recipe), media_type="text/markdown; charset=utf-8")

    if format == "pdf":
        return Response(
            content=to_pdf(recipe),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{pdf_filename(recipe)}"',
            },
        )

    return JSONResponse(to_jsonld(recipe))
