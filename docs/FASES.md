# Fases del proyecto — estado de avance

> Documento vivo. Última actualización: **14 de diciembre de 2026**.
> Referencia: `Recetario con IA Requerimientos del proyecto.md` (sección 7).

## Leyenda

| Símbolo | Significado |
| --- | --- |
| ✅ | Completada y verificada |
| 🟡 | En curso: código hecho, validación pendiente |
| ⬜ | Pendiente |
| ⏸️ | Retirada o bloqueada por una decisión o dependencia externa |

---

## 0. Pivote: solo descripción (14 dic 2026)

El proyecto se reorientó: **ya no se descarga el video ni el audio**. De un
enlace de TikTok solo se leen los metadatos y la descripción pública con
`yt-dlp` (`skip_download=True`), y esa descripción se organiza como receta. La
entrada manual sigue existiendo para pegar la descripción a mano.

**Por qué.** El lote de 15 videos de validación era casi todo receta hablada: el
audio aportaba texto, pero el OCR de fotogramas solo recuperaba títulos y ruido,
y la descarga/transcripción añadía tiempo, dependencias (ffmpeg,
faster-whisper, Tesseract) y modos de fallo. El valor del producto está en
ordenar el texto que el autor ya escribió, no en reconstruirlo.

| Antes | Ahora |
| --- | --- |
| Descarga de audio/video con yt-dlp | Lectura de metadatos y descripción (`skip_download`) |
| Transcripción con faster-whisper | — |
| Frames con ffmpeg + OCR/visión | — |
| Agente que decidía fuentes y herramientas | Pipeline fijo: leer → extraer → guardar |
| Etapas `descargando`, `transcribiendo`, `leyendo_pantalla`, `extrayendo`, `guardando` | Etapas `leyendo`, `extrayendo`, `guardando` |
| Error `transcripcion_vacia` | Error `descripcion_vacia` |
| Receta sin foto | Foto JPG/PNG/WebP (10 MB) y enlace de video opcional |

**Retirado del código:** `adapters/frames.py`, `adapters/ocr.py`,
`adapters/vision.py`, `adapters/whisper_transcriber.py`, `pipeline/agent.py`,
`domain/agent.py`, `vision_factory.py`, `evals/screen_text.py` y sus pruebas.
También se quitaron los extras `audio`/`ocr`, las variables de Whisper, frames,
OCR y visión, y los paquetes ffmpeg/Tesseract de la imagen Docker.

**Añadido:**

- `Recipe.image_url` y `Recipe.video_url`, con validación de URL `http(s)`.
- `PUT /api/v1/recipes/{id}/image` (cuerpo binario, sin `python-multipart`) y
  `DELETE /api/v1/recipes/{id}/image`; las fotos viven en `data/media/recipes` y
  se sirven en `/media/recipes/{archivo}`.
- Validación de la foto por firma binaria (JPG, PNG, WebP) y tope de 10 MB.
- Selector de foto con vista previa, botón de quitar y campo de enlace de video
  en `RecipeForm`; tarjeta y página de receta muestran la portada y el video.
- Paleta verde: cuerpo verde bosque, páginas crema y acentos esmeralda; `danger`
  reservado para errores y borrado.

**Verificación del pivote:** 140 pruebas de backend, `ruff` y `mypy` en verde;
frontend con `lint`, `typecheck`, `build` y los 2 casos E2E de Playwright en
verde.

---

## 1. Resumen general

| Fase | Alcance | Estado | Criterio de aceptación | Verificación |
| --- | --- | --- | --- | --- |
| **F1** | MVP sin interfaz: descripción → receta JSON validada por CLI | 🟡 **En curso** | 10 de 15 descripciones producen JSON válido | Metadatos 15/15 verificados; extracción real con modelo gratuito verificada en la fixture 01; falta correr el lote de 15 descripciones |
| **F2** | Persistencia y API REST | ✅ **Completada** | OpenAPI publicado, integración en verde, reprocesar no duplica | CRUD, foto/video, exportación, trabajos en segundo plano y 140 tests en verde |
| **F3** | Frontend: libro, foto, edición, aprobación, exportación | ✅ **Completada** | Flujo e2e completo en CI | E2E de Playwright (2 casos), PDF, lint/typecheck/build y CI de backend/frontend/e2e |
| **F4** | Frames y agente con herramientas | ⏸️ **Retirada** | Mejora medible frente a F1 en videos con texto en pantalla | Sustituida por el pivote: solo descripción. El código y sus pruebas se eliminaron |
| **F5** | Cola, reintentos y despliegue | ✅ **Completada** | `docker compose up` levanta todo y CI en verde | Compose verificado en local (Postgres + pgvector, worker Celery, alta y búsqueda) y CI en verde |
| **F6** | Evals, búsqueda semántica y MCP | ⬜ Pendiente | Reporte de evals en README, búsqueda por significado, MCP con 3 herramientas | — |

**Avance global estimado:** F2, F3 y F5 cerradas; F1 con el núcleo y la
extracción real verificados, pendiente el lote de 15 descripciones; F4 retirada;
F6 sin empezar (≈ 75 %).

---

## 2. F1 · MVP sin interfaz 🟡

**Objetivo:** demostrar que el núcleo funciona — de una descripción (pegada o
leída de un enlace) a una receta estructurada, validada y trazable — antes de
añadir base de datos o interfaz.

### 2.1 Completado

| Área | Entregable | Estado |
| --- | --- | --- |
| Entorno | `.venv` con Python 3.11.15, `pip` actualizado | ✅ |
| Dependencias | `backend/pyproject.toml` con extras `api`, `queue` y `dev` | ✅ |
| Configuración | `.env.example`, `Settings` con prefijo `RECETARIO_` | ✅ |
| Esquema | `domain/schemas.py`: `Recipe`, `RecipeDraft`, `Ingredient`, `Step`, `Source`, `Extraction`, `Status`, `image_url`, `video_url` | ✅ |
| Unidades | `domain/units.py`: normalización al conjunto fijo de RF-22 y parseo de cantidades | ✅ |
| Contexto | `domain/content.py`: metadatos + descripción con etiquetas de fuente (RF-13); sin audio ni pantalla | ✅ |
| Evidencia | Inferencia de `evidence` por búsqueda en la descripción (RE-01) | ✅ |
| Confianza | `domain/confidence.py`: puntaje global y por campo, flags de revisión (RF-24, RF-25) | ✅ |
| Reglas | `domain/validation.py`: validación de negocio y estado final | ✅ |
| URLs | `domain/urls.py`: validación y normalización de enlaces de TikTok (RF-01) | ✅ |
| Puertos | `VideoExtractor` (metadatos) y `RecipeLLM` (RF-05, RNF-09) | ✅ |
| Adaptadores | Manual (RF-04), yt-dlp con guardia SSRF en modo metadatos, OpenAI/instructor | ✅ |
| Proveedor LLM | Adaptador OpenCode local (`opencode run`) + adaptador API OpenAI, seleccionables por `RECETARIO_LLM_PROVIDER` | ✅ |
| Agente OpenCode | `.opencode/agents/recetario-extractor.md`: mínimo, sin `model`, `steps` ni `permissions` (el tier gratuito los rechaza); solo devuelve JSON | ✅ |
| Pipeline | `pipeline/extract_recipe.py`: LLM → ensamblado → validación con reintentos (RF-23) | ✅ |
| CLI | `recetario parse` y `recetario ingest` (`--url`, `--description-file`/`--caption-file`, `--dry-run`, `--out`) | ✅ |
| Fixtures | `caption_01.txt` (descripción completa) y `nonrecipe_01.txt` (no-receta) | ✅ |
| Pruebas | **140 tests** en total (dominio, adaptadores, API, trabajos, cola y foto/video), cobertura >90 % en dominio | ✅ |
| Calidad | `ruff check`, `ruff format --check` y `mypy` limpios | ✅ |

### 2.2 Pendiente para cerrar F1

| Tarea | Por qué falta | Prioridad |
| --- | --- | --- |
| Ejecutar el pipeline con LLM real sobre las fixtures | **Resuelto:** con el prompt aplanado, el agente mínimo y la dificultad normalizada, `deepseek-v4.1-flash-free` y `big-pickle` extraen la fixture 01 (5 ingredientes, 3 pasos, confianza 0.9–0.95) | — |
| Contar 10/15 JSON válidos con las 15 descripciones reales | Los metadatos (15/15) ya están verificados; falta correr el lote completo con el modelo gratuito y la descripción como única fuente | Alta |

> **Verificado con datos reales (11 nov 2026):** las 15 URLs de TikTok
> respondieron con yt-dlp 2026.10.26 (duraciones 14–164 s, descripciones de
> 59–1850 caracteres). El pivote elimina la transcripción y el OCR, que eran
> las partes que fallaban o no aportaban.
>
> **Verificado con LLM real (30 nov 2026):** la fixture 01 produce una receta
> válida con 5 ingredientes, 3 pasos y confianza 0.9–0.95, tanto por CLI como
> por la API local (`POST /api/v1/jobs` → `lista`, 15 s). Los fallos anteriores
> no eran de cuota: `opencode run` solo lee la primera línea del mensaje, el
> agente declaraba `steps`/`permissions` (el tier gratuito los rechaza con
> `provider.free-limit`) y `difficulty: "fácil"` no coincidía con el enum.

### 2.3 Cómo verificar el estado actual

```powershell
# Pruebas
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# Cobertura
cd backend
..\.venv\Scripts\python.exe -m pytest tests --cov=app --cov-report=term

# Linter y tipos (desde backend/)
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m mypy app

# CLI
cd ..
.\.venv\Scripts\python.exe -m app.cli parse "1 1/2 tazas de harina integral"
.\.venv\Scripts\python.exe -m app.cli ingest --description-file fixtures\caption_01.txt --dry-run
```

---

## 3. F2 · Persistencia y API ✅

**Objetivo:** que la receta deje de ser un archivo JSON y pase a vivir en una API
con base de datos, estados de trabajo e idempotencia.

### 3.1 Completado

| Área | Entregable | Estado |
| --- | --- | --- |
| Base de datos | SQLite con SQLAlchemy 2.0: `sources`, `recipes`, `ingredients`, `steps`, `tags`, `recipe_tags`, `jobs`, `job_events` | ✅ |
| Migración aditiva | `init_db` añade `image_url` y `video_url` a bases existentes (`create_all` no altera tablas) | ✅ |
| Repositorio | Conversión dominio ↔ filas, guardado idempotente por URL (RP-02) | ✅ |
| API de recetas | `POST`, `GET` (lista y detalle), `PATCH`, `DELETE` | ✅ |
| Foto | `PUT /recipes/{id}/image` (binario), `DELETE /recipes/{id}/image` y `GET /media/recipes/{archivo}` | ✅ |
| Video | `video_url` validado como `http(s)` en alta y edición | ✅ |
| Alta manual | `POST /api/v1/recipes` sin video; se aprueba al guardar (`confianza 1.0`, sin flags) | ✅ |
| Edición | `PATCH` de título, ingredientes, pasos, etiquetas, estado, foto y video | ✅ |
| Búsqueda | `GET /api/v1/recipes?q=` por título e ingrediente | ✅ |
| Exportación | JSON-LD (schema.org/Recipe) y Markdown, con foto y video | ✅ |
| Trabajos | `POST /api/v1/jobs`, `GET /jobs/{id}`, `retry`, `cancel` con estados `en_cola/procesando/lista/fallida/cancelada` | ✅ |
| Etapas | `leyendo → extrayendo → guardando`, visibles para el polling de la UI | ✅ |
| Errores | Códigos estables: `url_invalida`, `descarga_bloqueada`, `descripcion_vacia`, `esquema_invalido`, `cuota_agotada`, `no_es_receta`, `error_interno` | ✅ |
| Procesamiento | `ThreadJobRunner` en hilos daemon; sustituible por una cola real en F5 | ✅ |
| CORS | Orígenes locales configurables (`cors_origins` + `cors_origin_regex`) | ✅ |
| OpenAPI | Generado automáticamente en `/docs` y `/openapi.json` | ✅ |
| Pruebas | 140 tests: CRUD, búsqueda, exportación, duplicados, validación, foto/video, trabajos, clasificación de errores, idempotencia y reintentos | ✅ |

### 3.2 Pendiente (no bloquea el criterio de aceptación)

| Tarea | Prioridad |
| --- | --- |
| Migraciones con Alembic | Media |
| Exportación a PDF con la foto | Baja |
| Pruebas de integración con Postgres | Media |

### 3.3 Cómo probarla

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.asgi:app --reload
```

Documentación interactiva en <http://127.0.0.1:8000/docs>.

### Criterio de aceptación

OpenAPI publicado; pruebas de integración en verde; reprocesar la misma URL no
duplica recetas.

### Dependencias

- **Resuelto:** SQLite hasta F5, migración a Postgres en el despliegue.
- F1 estable.

---

## 4. F3 · Frontend ✅

**Objetivo:** que el flujo completo se pueda usar sin consola, con una
experiencia de **libro de recetas**: una receta por página.

### Diseño de producto: el recetario como libro

| Elemento | Comportamiento |
| --- | --- |
| Vista principal | Libro abierto a dos páginas: receta a la izquierda (foto e ingredientes) y pasos a la derecha, o una receta por página en móvil |
| Navegación | Pasar página con botones, teclado (← →) y contador de posición; la estantería hace de índice |
| Portada | Estantería o portada del libro con el listado, la búsqueda y tarjetas con foto |
| Edición | Editar ingredientes y pasos en la misma página, sin salir del libro |
| Foto y video | Selector de foto con vista previa y botón de quitar; enlace de video opcional |
| Alta manual | Crear una receta desde cero: formulario con foto, video, ingredientes, pasos, tiempos y etiquetas |
| Estados | Marcar visualmente las recetas `por_revisar` (cinta verde) |
| Exportación | JSON-LD, Markdown y PDF desde la página de la receta |
| Accesibilidad | Navegación completa por teclado y contraste AA (RNF-12) |

### Tareas

1. Proyecto Next.js + TypeScript estricto + Tailwind en `frontend/`.
2. Componente `Book` con paginación, índice y atajos de teclado.
3. Página de receta con foto, ingredientes, pasos, tiempos, etiquetas y fuente.
4. Edición en línea de ingredientes y pasos (PATCH a la API).
5. Formulario de alta manual con foto y enlace de video.
6. Pantalla de ingesta: pegar una URL o la descripción del video.
7. Pantalla de estado del trabajo con polling cada 2 s.
8. Listado con búsqueda, filtros y paginación.
9. Aprobación de recetas `por_revisar` (RF-32).
10. Botones de exportación JSON-LD / Markdown / PDF.
11. Accesibilidad básica WCAG 2.1 AA (RNF-12).
12. Test e2e con Playwright y LLM/descarga simulados.

### 4.1 Completado

| Área | Entregable | Estado |
| --- | --- | --- |
| Proyecto | Next.js 16 (App Router), React 19, TypeScript estricto y Tailwind 4 | ✅ |
| Paleta | Verde bosque + crema + acentos esmeralda; `danger` para errores y borrado | ✅ |
| Estantería | Portada con búsqueda (título/ingrediente), filtros por estado y tarjetas con foto y lomo de color | ✅ |
| Libro | Vista a doble página: foto e ingredientes a la izquierda, pasos y fuente a la derecha; una columna en móvil | ✅ |
| Navegación | Botones anterior/siguiente, contador de página y flechas ← → del teclado | ✅ |
| Edición | `RecipeForm` reutilizable: título, tiempos, raciones, ingredientes, pasos, etiquetas, utensilios, foto y video; guarda con `PATCH` + subida binaria | ✅ |
| Alta manual | `/nueva`: receta sin video; entra aprobada y sin banner de revisión | ✅ |
| Ingesta | `/importar`: URL de TikTok o descripción pegada; polling cada 2 s y línea de etapas | ✅ |
| Estados | Insignias `aprobada/por_revisar/descartada` y cinta de aviso con los flags del modelo | ✅ |
| Acciones | Aprobar, borrar, imprimir (`window.print`), exportar JSON-LD, Markdown y PDF | ✅ |
| Responsive | Diseño de escritorio, tableta y móvil | ✅ |
| Calidad | `npm run lint`, `npm run typecheck` y `npm run build` limpios | ✅ |
| E2E | Playwright sobre la app real: alta manual/edición/PDF/búsqueda e ingesta simulada con revisión y aprobación | ✅ |
| CI | GitHub Actions: backend (ruff, mypy, pytest), frontend (lint, typecheck, build) y e2e (Chromium) | ✅ |

### 4.2 Pendiente (no bloquea el criterio de aceptación)

| Tarea | Prioridad |
| --- | --- |
| Paginación real en la estantería cuando haya muchas recetas | Baja |
| Revisión visual con datos reales (los e2e usan datos simulados) | Baja |
| Recorte o redimensionado de la foto antes de subirla | Baja |

### 4.3 Cómo probarla

```powershell
# 1) API
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.asgi:app --reload

# 2) Libro (en otra terminal)
cd frontend
npm install
cmd /c "npm run dev"
```

Abrir <http://localhost:3000>. La URL de la API se configura con
`NEXT_PUBLIC_API_URL` (por defecto `http://127.0.0.1:8000`).

### Criterio de aceptación

El flujo e2e completo (pegar descripción → ver estado → revisar → aprobar →
editar → exportar) pasa en CI, y se puede crear una receta manual con foto y
video.

### Dependencias

- F2 con los endpoints estables, incluido `POST /recipes` y la subida de foto.

---

## 5. F4 · Frames y agente ⏸️ Retirada

**Objetivo histórico:** cubrir recetas que solo están en el texto en pantalla y
demostrar un agente que decide qué fuentes usar.

**Estado:** retirada en el pivote del 14 dic 2026. Se eliminaron el muestreo de
fotogramas con ffmpeg, los lectores OCR/visión, las herramientas del agente
(`transcribe_audio`, `extract_frames`, `validate_recipe`, `ask_user`), las
reglas RA-01/RA-02, la traza por herramienta y la eval `app.evals.screen_text`.

**Qué queda de aquella fase:**

- La traza de trabajos en `job_events`, ahora con tres pasos fijos
  (`get_metadata`, `extract_recipe`, `save_recipe`).
- La lectura de metadatos con `get_metadata`, sin descargar el video.
- El aprendizaje de la validación real: de los 15 videos, **15/15 metadatos**,
  **12/15 con audio transcribible**, pero el OCR solo recuperaba títulos
  (`ARROZ`, `Papas rellenas`, `Sopa de papa CREMOSA`) y ruido de logotipos;
  ningún video mostraba ingredientes con cantidad en pantalla. Por eso la
  transcripción y el OCR no justificaban su coste.

**Motivo de no cerrarla:** la mejora frente a F1 no era medible con el lote
disponible y el producto podía resolverse con la descripción pública. El
criterio de F4 queda anulado; F6 recoge las evals del flujo nuevo.

---

## 6. F5 · Cola y despliegue ✅

**Objetivo:** pasar de un proceso síncrono a un sistema operable y reproducible.

### 6.1 Completado

| Área | Entregable | Estado |
| --- | --- | --- |
| Cola | Celery 5.7 + Redis; `CeleryJobRunner` y `build_job_runner` seleccionables con `RECETARIO_JOB_RUNNER` | ✅ |
| Idempotencia | `_claim` con `UPDATE ... WHERE status='en_cola'`: una reentrega o un doble submit no duplica el trabajo | ✅ |
| Reintentos | Solo errores transitorios (`descarga_bloqueada`, `error_interno`), espera 5 s → 10 s → 20 s, máximo 3 y tope de 300 s (RP-01, RP-03) | ✅ |
| Reintento manual | `POST /api/v1/jobs/{id}/retry` vuelve a encolar un trabajo fallido o cancelado (RP-04) | ✅ |
| Cancelación | `POST /api/v1/jobs/{id}/cancel`; el worker comprueba el estado antes de guardar (RP-05) | ✅ |
| Persistencia | El mismo modelo SQLAlchemy funciona con SQLite y Postgres (`psycopg`) | ✅ |
| Compose | `db` (pgvector/pg16), `redis`, `api`, `worker`, `frontend`, con healthchecks y volúmenes | ✅ |
| Imágenes | Backend Python 3.11 slim (sin ffmpeg ni Tesseract); frontend Next.js standalone multi-stage | ✅ |
| Fotos | `RECETARIO_MEDIA_DIR=/app/data/media` sobre el volumen `./data:/app/data` | ✅ |
| Configuración | `.env.example` con cola, Postgres, reintentos y carpeta de medios; `.env` opcional en Compose | ✅ |
| CI | `pip-audit`, `npm audit`, build de ambas imágenes y `dependency-review` en pull requests | ✅ |
| Pruebas | 11 tests nuevos de idempotencia, reentrega, requeue, códigos reintentables, backoff y selección de runner | ✅ |

### 6.2 Cómo probarla

```powershell
# Desarrollo local: hilos, sin Redis
RECETARIO_JOB_RUNNER=thread

# Docker: Postgres + Redis + Celery + frontend
docker compose up --build -d
docker compose ps
docker compose logs -f worker
```

La verificación mínima es crear una receta manual con foto desde el libro y
comprobar que aparece en Postgres y en `/media`; después, encolar una URL y ver
el trabajo pasar por
`en_cola → procesando → leyendo → extrayendo → guardando → lista` en los logs
del worker.

### 6.3 Verificación real

| Comprobación | Resultado |
| --- | --- |
| `docker compose config --quiet` | ✅ |
| `docker compose build` | ✅ imágenes `recetario-api`, `recetario-worker` y `recetario-frontend` |
| `docker compose up -d` | ✅ 5 servicios; `api`, `db` y `redis` en `healthy` |
| `/health`, `/docs` y frontend | ✅ `ok`, HTTP 200 y HTTP 200 en <http://localhost:3000> |
| Worker Celery | ✅ conectado a Redis, registra `recetario.process_job` y consume trabajos |
| Reintentos | ✅ un error transitorio se reprograma con espera creciente; un error de configuración termina en `fallida` sin reintentar |
| Postgres | ✅ 8 tablas creadas y extensión `vector` disponible |
| Alta manual + búsqueda | ✅ `POST /api/v1/recipes` crea la receta en Postgres y `GET /api/v1/recipes?q=patatas` la encuentra |
| `pytest`, `ruff`, `mypy` | ✅ 140 tests, sin hallazgos |
| `pip-audit --skip-editable` | ✅ sin vulnerabilidades |
| `npm audit --audit-level=high` | ✅ 0 altas/críticas (7 moderadas en tooling de ESLint) |
| E2E de Playwright | ✅ 2 casos en verde |
| CI de GitHub Actions | ✅ backend, frontend, E2E y Docker en verde |

La verificación con Postgres destapó un fallo que SQLite ocultaba: la búsqueda
usaba `SELECT DISTINCT` sobre una tabla con columnas JSON y Postgres no define
igualdad para `json`. Se sustituyó por una subconsulta sobre `ingredients`, que
funciona igual en ambos motores.

### Criterio de aceptación

`docker compose up` levanta todo desde cero y el CI queda en verde.

### Dependencias

- F2 y F3 terminadas.

---

## 7. F6 · Evals, búsqueda y MCP ⬜

**Objetivo:** convertir la calidad en una cifra y cerrar los entregables del CV.

### Tareas

1. Dataset de 15–20 videos anotados a mano (ES/EN), con sus descripciones y tres
   tipos de caso: receta completa en la descripción, descripción incompleta y
   no-receta.
2. Fixtures de descripciones para que las evals corran sin TikTok.
3. Script de métricas: recall/precisión de ingredientes, exactitud de cantidad
   y unidad, cobertura y orden de pasos, esquema válido al primer intento,
   detección de no-receta, latencia y costo.
4. Reportes versionados en `evals/reports/` con modelo y versión del prompt.
5. Búsqueda por texto y búsqueda semántica con `pgvector` (RF-35).
6. Escalado de porciones (RF-34), etiquetas sugeridas (RF-33), favoritas y
   lista de compras (RF-37).
7. Servidor MCP con `buscar_receta`, `agregar_receta`, `obtener_receta` (RF-42).
8. README final: arquitectura, decisiones, límites, resultados y GIF de demo.
9. Nota legal y licencia (RNF-07).

### Criterio de aceptación

Reporte de evals en el README; búsqueda por significado funcionando; MCP con
tres herramientas.

### Dependencias

- F1–F5 terminadas.

---

## 8. Mapa de requerimientos por fase

| Bloque | Requerimientos | Fase principal |
| --- | --- | --- |
| Ingesta | RF-01, RF-02, RF-04 | F1 |
| Ingesta (idempotencia, lote) | RF-03, RF-06 | F2 / F5 |
| Multimodal | RF-10, RF-11, RF-13, RF-14 | F1 (solo descripción) |
| Texto en pantalla | RF-12 | ⏸️ Retirado |
| Estructuración y validación | RF-20 – RF-26 | F1 |
| Foto y enlace de video | RF-14, RF-40 | F2 / F3 |
| Recetario | RF-30 – RF-32 | F2 / F3 |
| Búsqueda, filtros, escalado | RF-33 – RF-36 | F6 |
| Favoritas y lista de compras | RF-37 | F6 |
| Exportación e integración | RF-40, RF-41, RF-43 | F2 |
| Servidor MCP | RF-42 | F6 |
| Agente | RA-01 – RA-06 | ⏸️ Retirado |
| Configuración del modelo | RA-07 | F1 ✅ |
| Pipeline asíncrono | RP-01 – RP-06 | F5 |
| Rendimiento, costo, seguridad | RNF-01 – RNF-06 | F1 / F5 |
| Observabilidad | RNF-08 | F5 |
| Mantenibilidad y calidad | RNF-09, RNF-10 | F1 ✅ / continuo |
| Portabilidad | RNF-11 | F5 |
| Accesibilidad | RNF-12 | F3 |
| Documentación | RNF-13 | F6 |

---

## 9. Próximos pasos inmediatos

1. **Cerrar F1** cuando la cuota del modelo se restablezca: correr
   `ingest --url` sobre los 15 videos, quedarse con la descripción y contar
   10/15 JSON válidos. Los metadatos ya están verificados.
2. **Probar el flujo nuevo de punta a punta** con una receta real: importar por
   URL, editar, subir foto, guardar video y exportar.
3. **F5 cerrada:** `docker compose up --build -d` verificado en local y CI en
   verde. Siguiente hito: F6 (evals del flujo de descripción, búsqueda semántica
   y MCP).

---

## 10. Decisiones abiertas que afectan las próximas fases

| Decisión | Afecta | Estado |
| --- | --- | --- |
| Modelo de lenguaje y tope de costo | F1, F6 | **Resuelto:** OpenCode local con `deepseek-v4.1-flash-free`; adaptador OpenAI como alternativa |
| Postgres desde F2 o SQLite hasta F5 | F2, F5 | **Resuelto:** SQLite hasta F5 (`data/recetario.db`), sin Alembic todavía |
| Descargar video/audio o solo leer la descripción | F1, F4, F6 | **Resuelto (14 dic 2026):** solo metadatos y descripción; F4 retirada |
| Visión vs OCR para texto en pantalla | F4 | ⏸️ Anulada con el pivote |
| Política del agente | F4 | ⏸️ Anulada: pipeline fijo de tres etapas |
| Dónde se despliega la demo | F5 | **Resuelto:** Docker Compose local (Postgres + Redis + API + worker + frontend) |
| Dónde se guardan las fotos | F2, F5 | **Resuelto:** disco local (`data/media`), servido por la API; sin CDN |
| Repositorio público desde el inicio | F6 (dataset) | Pendiente |
| Transcripción local vs API | F1 | ⏸️ Anulada: no hay transcripción |
| Estilo del frontend | F3 | **Resuelto:** libro, una receta por página, paleta verde (ADR-004) |
| Ejecución de trabajos en F2 | F2, F5 | **Resuelto:** hilos daemon con interfaz `JobRunner`; cola real en F5 |
