"""Trabajos de ingesta en segundo plano (F2).

Un trabajo recorre siempre las mismas etapas: leer la descripción del video u
origen, extraer la receta con el LLM y guardarla. La API solo crea la fila y lo
lanza; aquí vive la lógica.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from enum import StrEnum
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.manual import build_metadata
from app.adapters.opencode_llm import OpenCodeQuotaError
from app.adapters.ytdlp_extractor import VideoDownloadError, YtDlpExtractor
from app.config import ConfigError, Settings
from app.db import repository
from app.db.models import JobEventRow, JobRow
from app.domain.content import RecipeContext
from app.domain.schemas import Recipe
from app.domain.urls import InvalidUrlError, normalize_tiktok_url
from app.domain.validation import BusinessRuleError, NotARecipeError
from app.llm_factory import build_llm
from app.pipeline.extract_recipe import ExtractionFailed, extract_recipe
from app.ports.llm import RecipeLLM

logger = logging.getLogger(__name__)

LLMFactory = Callable[[Settings], tuple[RecipeLLM, str]]
SessionFactory = sessionmaker[Session]


class JobStatus(StrEnum):
    EN_COLA = "en_cola"
    PROCESANDO = "procesando"
    LISTA = "lista"
    FALLIDA = "fallida"
    CANCELADA = "cancelada"


class JobStage(StrEnum):
    LEYENDO = "leyendo"
    EXTRAYENDO = "extrayendo"
    GUARDANDO = "guardando"


class JobErrorCode(StrEnum):
    URL_INVALIDA = "url_invalida"
    DESCARGA_BLOQUEADA = "descarga_bloqueada"
    DESCRIPCION_VACIA = "descripcion_vacia"
    ESQUEMA_INVALIDO = "esquema_invalido"
    CUOTA_AGOTADA = "cuota_agotada"
    NO_ES_RECETA = "no_es_receta"
    ERROR_INTERNO = "error_interno"


class JobCancelled(RuntimeError):
    """El usuario canceló el trabajo mientras se procesaba."""


class DescriptionEmptyError(RuntimeError):
    """La descripción del video llegó vacía."""


# Errores que merecen otro intento automático: la red y los fallos internos
# suelen ser transitorios. Los datos inválidos o la cuota no se reintentan solos.
RETRYABLE_ERROR_CODES = frozenset(
    {
        JobErrorCode.DESCARGA_BLOQUEADA,
        JobErrorCode.ERROR_INTERNO,
    }
)


def classify_error(exc: BaseException) -> JobErrorCode:
    """Traduce la excepción del pipeline a un código estable para la UI."""
    if isinstance(exc, ExtractionFailed) and exc.last_error is not None:
        exc = exc.last_error

    if isinstance(exc, OpenCodeQuotaError):
        return JobErrorCode.CUOTA_AGOTADA
    if isinstance(exc, NotARecipeError):
        return JobErrorCode.NO_ES_RECETA
    if isinstance(exc, DescriptionEmptyError):
        return JobErrorCode.DESCRIPCION_VACIA
    if isinstance(exc, InvalidUrlError):
        return JobErrorCode.URL_INVALIDA
    if isinstance(exc, VideoDownloadError):
        return JobErrorCode.DESCARGA_BLOQUEADA
    if isinstance(exc, (ValidationError, BusinessRuleError)):
        return JobErrorCode.ESQUEMA_INVALIDO
    if isinstance(exc, ConfigError):
        return JobErrorCode.ERROR_INTERNO
    return JobErrorCode.ERROR_INTERNO


def error_message(exc: BaseException) -> str:
    original = exc
    if isinstance(exc, ExtractionFailed) and exc.last_error is not None:
        exc = exc.last_error

    if isinstance(exc, OpenCodeQuotaError) and exc.retry_after_s:
        minutes = exc.retry_after_s / 60
        return f"cuota del modelo agotada; reintenta en ~{minutes:.0f} min"
    if isinstance(original, ExtractionFailed):
        return f"no se pudo extraer una receta válida: {exc}"
    return str(exc) or exc.__class__.__name__


# --------------------------------------------------------------------------- #
# Acceso a la fila del trabajo


def _load(session_factory: SessionFactory, job_id: str) -> tuple[str, str | None, dict[str, Any]]:
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None:
            raise LookupError(f"no existe el trabajo {job_id}")
        if job.status == JobStatus.CANCELADA:
            raise JobCancelled()
        return job.kind, job.source_url, dict(job.payload or {})


def _claim(session_factory: SessionFactory, job_id: str) -> bool:
    """Marca el trabajo como `procesando` de forma atómica.

    Es la pieza de idempotencia de F5: si dos workers reciben el mismo trabajo
    (reentrega de Redis, reintento o doble submit), solo uno gana el UPDATE.
    """
    with session_factory() as session:
        result = session.execute(
            update(JobRow)
            .where(JobRow.id == job_id, JobRow.status == JobStatus.EN_COLA.value)
            .values(
                status=JobStatus.PROCESANDO.value,
                stage=None,
                error_code=None,
                error_message=None,
            )
        )
        session.commit()
        return cast(Any, result).rowcount == 1


def _requeue(session_factory: SessionFactory, job_id: str, code: JobErrorCode) -> None:
    """Devuelve el trabajo a la cola para un reintento automático (RP-01)."""
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None or job.status == JobStatus.CANCELADA.value:
            return
        job.status = JobStatus.EN_COLA.value
        job.stage = None
        job.error_code = code.value
        job.error_message = "reintento automático programado"
        session.commit()


def _set_stage(session_factory: SessionFactory, job_id: str, stage: JobStage) -> None:
    """Cambia la etapa; si el trabajo fue cancelado, corta el procesamiento."""
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None:
            raise LookupError(f"no existe el trabajo {job_id}")
        if job.status == JobStatus.CANCELADA:
            raise JobCancelled()
        job.stage = stage.value
        session.commit()


def _record_event(
    session_factory: SessionFactory,
    job_id: str,
    tool: str,
    *,
    text: str,
    step: int = 0,
    duration_ms: int | None = None,
    ok: bool = True,
    error: str | None = None,
) -> None:
    """Deja una traza legible de lo que hizo el trabajo, para la UI."""
    with session_factory() as session:
        session.add(
            JobEventRow(
                job_id=job_id,
                tool=tool,
                input={"step": step},
                output={"text": text, "ok": ok, "error": error},
                duration_ms=duration_ms,
                cost_usd=0.0,
            )
        )
        session.commit()


def _finish(
    session_factory: SessionFactory,
    job_id: str,
    *,
    recipe: Recipe,
    duration_s: float,
    cost_usd: float = 0.0,
) -> None:
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None:
            return
        job.status = JobStatus.LISTA.value
        job.stage = None
        job.error_code = None
        job.error_message = None
        job.recipe_id = recipe.id
        job.duration_s = duration_s
        job.cost_usd = cost_usd
        session.commit()


def _fail(
    session_factory: SessionFactory,
    job_id: str,
    exc: BaseException,
    *,
    duration_s: float,
    cost_usd: float = 0.0,
    code: JobErrorCode | None = None,
) -> None:
    code = code or classify_error(exc)
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None or job.status == JobStatus.CANCELADA:
            return
        job.status = JobStatus.FALLIDA.value
        job.stage = None
        job.error_code = code.value
        job.error_message = error_message(exc)[:2000]
        job.duration_s = duration_s
        job.cost_usd = cost_usd
        session.commit()


def _mark_cancelled(session_factory: SessionFactory, job_id: str) -> None:
    with session_factory() as session:
        job = session.get(JobRow, job_id)
        if job is None:
            return
        job.status = JobStatus.CANCELADA.value
        job.stage = None
        session.commit()


# --------------------------------------------------------------------------- #
# Construcción del contexto y extracción


def _description_from_payload(payload: dict[str, Any]) -> str:
    for key in ("description", "caption"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value
    return ""


def _context_from_text(job_id: str, payload: dict[str, Any]) -> RecipeContext:
    video_url = str(payload.get("video_url") or "").strip()
    metadata = build_metadata(
        url=video_url or f"manual://{job_id}",
        caption=_description_from_payload(payload),
        author=payload.get("author"),
    )
    return RecipeContext(metadata=metadata)


async def _recipe_from_url(
    session_factory: SessionFactory,
    job_id: str,
    url: str,
    settings: Settings,
    llm: RecipeLLM,
    model: str,
) -> Recipe:
    """Lee la descripción pública del video y la organiza como receta."""
    extractor = YtDlpExtractor(tmp_dir=settings.tmp_dir)

    _set_stage(session_factory, job_id, JobStage.LEYENDO)
    started = time.monotonic()
    metadata = await extractor.get_metadata(url)
    caption = metadata.caption.strip()
    _record_event(
        session_factory,
        job_id,
        "get_metadata",
        text=f"descripción de {len(caption)} caracteres",
        step=1,
        duration_ms=round((time.monotonic() - started) * 1000),
    )

    if not caption:
        raise DescriptionEmptyError(
            "el video no tiene descripción útil; pégala a mano para crear la receta"
        )

    _set_stage(session_factory, job_id, JobStage.EXTRAYENDO)
    started = time.monotonic()
    recipe = await extract_recipe(
        RecipeContext(metadata=metadata),
        llm,
        max_retries=settings.max_validation_retries,
        platform="tiktok",
        model_name=model,
    )
    _record_event(
        session_factory,
        job_id,
        "extract_recipe",
        text=f"receta: {recipe.title}",
        step=2,
        duration_ms=round((time.monotonic() - started) * 1000),
    )

    return recipe.model_copy(
        update={"video_url": metadata.canonical_url or metadata.url}
    )


async def _recipe_from_text(
    session_factory: SessionFactory,
    job_id: str,
    payload: dict[str, Any],
    llm: RecipeLLM,
    model: str,
    max_retries: int,
) -> Recipe:
    context = _context_from_text(job_id, payload)
    if not context.caption:
        raise DescriptionEmptyError("pega la descripción del video para crear la receta")

    _set_stage(session_factory, job_id, JobStage.EXTRAYENDO)
    started = time.monotonic()
    recipe = await extract_recipe(
        context,
        llm,
        max_retries=max_retries,
        platform="manual",
        model_name=model,
    )
    _record_event(
        session_factory,
        job_id,
        "extract_recipe",
        text=f"receta: {recipe.title}",
        step=1,
        duration_ms=round((time.monotonic() - started) * 1000),
    )

    video_url = str(payload.get("video_url") or "").strip()
    return recipe.model_copy(update={"video_url": video_url or None})


# --------------------------------------------------------------------------- #
# Procesamiento


async def process_job(
    job_id: str,
    session_factory: SessionFactory,
    settings: Settings,
    llm_factory: LLMFactory = build_llm,
) -> JobErrorCode | None:
    """Ejecuta un trabajo de principio a fin.

    Devuelve el código de error si falló (para que la cola decida si reintenta)
    y `None` si terminó bien, se canceló o ya lo había tomado otro worker.
    Nunca propaga errores del pipeline.
    """
    started = time.monotonic()

    if not _claim(session_factory, job_id):
        logger.info("trabajo %s ya no está en cola; se ignora", job_id)
        return None

    def save_recipe(recipe: Recipe) -> Recipe:
        _set_stage(session_factory, job_id, JobStage.GUARDANDO)
        with session_factory() as session:
            saved, _created = repository.save_recipe(session, recipe)
        _record_event(
            session_factory,
            job_id,
            "save_recipe",
            text="receta guardada",
            step=3,
        )
        return saved

    try:
        kind, source_url, payload = _load(session_factory, job_id)
        llm, model = llm_factory(settings)

        if kind == "url":
            if not source_url:
                raise InvalidUrlError("el trabajo no tiene URL de origen")
            recipe = await _recipe_from_url(
                session_factory,
                job_id,
                normalize_tiktok_url(source_url),
                settings,
                llm,
                model,
            )
        else:
            recipe = await _recipe_from_text(
                session_factory,
                job_id,
                payload,
                llm,
                model,
                settings.max_validation_retries,
            )

        recipe = await asyncio.to_thread(save_recipe, recipe)
        _finish(
            session_factory,
            job_id,
            recipe=recipe,
            duration_s=time.monotonic() - started,
        )
        return None
    except JobCancelled:
        _mark_cancelled(session_factory, job_id)
        return None
    except Exception as exc:  # el pipeline falla de muchas formas posibles
        logger.warning("trabajo %s falló: %s", job_id, exc, exc_info=True)
        code = classify_error(exc)
        _fail(
            session_factory,
            job_id,
            exc,
            duration_s=time.monotonic() - started,
            code=code,
        )
        # Una configuración incompleta no se arregla reintentando: se marca el
        # fallo y se deja que el usuario corrija la llave o el proveedor.
        return None if isinstance(exc, ConfigError) else code
