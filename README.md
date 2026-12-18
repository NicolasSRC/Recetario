# Recetario con IA

Lee la descripción pública de un video de cocina (o el texto que pegues a mano)
y la convierte en una receta estructurada, validada y guardada en un recetario
propio que se puede buscar, editar y exportar. Cada receta puede llevar una foto
y, si quieres, el enlace del video original.

> **Estado:** F2, F3 y F5 completadas. El proyecto se reorientó para **no
> descargar el video ni el audio**: solo se leen metadatos y descripción con
> `yt-dlp`. Se retiraron transcripción, fotogramas, OCR, visión y el agente por
> herramientas. Backend con 140 pruebas, `ruff` y `mypy` en verde; frontend con
> lint, typecheck, build y E2E en verde.
> Ver [`docs/FASES.md`](docs/FASES.md).

## Qué resuelve

- Ingesta desde una URL de TikTok leyendo **solo** metadatos y descripción
  pública; no se descarga el video ni el audio.
- Entrada manual pegando la descripción del video, para cuando el enlace falla o
  el video no trae texto útil.
- Extracción a un esquema único, compatible con schema.org/Recipe.
- Validación con reintentos y marca `por_revisar` cuando falta evidencia.
- Foto de la receta (JPG, PNG o WebP, hasta 10 MB) y enlace de video opcional.
- Trabajos de ingesta en segundo plano con etapas (`leyendo`, `extrayendo`,
  `guardando`), reintentos, cancelación y traza de cada paso.
- Recetario en forma de libro: una receta por pliego, editable y exportable a
  JSON-LD, Markdown y PDF.
- Alta manual de recetas sin video, aprobadas al guardar.

## Stack

| Capa | Elección |
| --- | --- |
| Lenguaje | Python 3.11 |
| Esquema y validación | Pydantic 2 |
| LLM | OpenCode local (`deepseek-v4.1-flash-free`) u API compatible con OpenAI |
| Lectura de la descripción | yt-dlp en modo metadatos (`skip_download`) |
| Fotos | Disco local en `data/media`, servidas en `/media` |
| API y base de datos | FastAPI + SQLAlchemy 2 + SQLite (Postgres con Docker) |
| Frontend | Next.js 16 + React 19 + TypeScript + Tailwind 4 |

## Arranque local (desarrollo)

### 1. Requisitos

| Herramienta | Para qué |
| --- | --- |
| Python 3.11 | Backend |
| Node.js 22 | Libro (frontend) |
| OpenCode | LLM local sin llave (o una API compatible con OpenAI) |

Ya no hacen falta `ffmpeg`, `faster-whisper` ni Tesseract.

### 2. Instalación (una sola vez)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -e "backend[api,queue,dev]"
Copy-Item .env.example .env
```

Si PowerShell bloquea la activación, usa
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` o llama
directamente a `.\.venv\Scripts\python.exe`.

Extras incluidos:

- `api`: FastAPI, SQLAlchemy, PDF y driver de Postgres.
- `queue`: Celery y Redis (Docker).
- `dev`: pytest, ruff, mypy y pip-audit.

### 3. Arrancar el backend

En una terminal, desde la raíz del repositorio:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.asgi:app --reload --port 8000
```

Comprobar:

- Salud: <http://127.0.0.1:8000/health>
- Documentación interactiva: <http://127.0.0.1:8000/docs>

La base de datos SQLite (`backend/data/recetario.db`) y la carpeta de fotos
(`backend/data/media`) se crean solas al arrancar. Los trabajos se ejecutan en
hilos (`RECETARIO_JOB_RUNNER=thread`), sin Redis.

### Modelos gratuitos de OpenCode

El backend local usa `RECETARIO_LLM_PROVIDER=opencode` por defecto y no necesita
llave. El modelo se elige con `RECETARIO_OPENCODE_MODEL`; el valor recomendado es
`opencode/deepseek-v4.1-flash-free`.

La cuota gratuita es **por modelo**. Si uno se agota (`provider.free-limit`),
cambia a otro `*-free` sin tocar el código:

```dotenv
RECETARIO_OPENCODE_MODEL=opencode/big-pickle
# Alternativas probadas: opencode/mimo-v2.6-flash-free, opencode/beam-free,
# opencode/flint-40b-free, opencode/iceman-free,
# opencode/nemotron-3.5-lightning-free, opencode/nemotron-3.5-super-vl-free.
```

El agente `.opencode/agents/recetario-extractor.md` no debe fijar `model`,
`steps` ni `permissions`: el tier gratuito rechaza esas reglas con
`provider.free-limit`. El adaptador pasa el modelo con `--model` y aplana el
prompt a una sola línea, porque `opencode run` solo lee la primera línea del
mensaje posicional.

Los modelos `opencode/*-free` no se pueden llamar por HTTP desde fuera de
OpenCode; por eso el backend local ejecuta el CLI. Los créditos de Console y las
suscripciones Go son productos distintos.

Docker no incluye OpenCode. Para usar los modelos gratuitos con el frontend de
Docker, detén la API y el worker de Compose y arranca el backend en el host
contra el Postgres de Docker:

```powershell
docker compose stop api worker
cd backend
$env:RECETARIO_DATABASE_URL="postgresql+psycopg://recetario:recetario@127.0.0.1:5432/recetario"
# Si definiste POSTGRES_PORT en .env, usa ese mismo puerto en la URL.
$env:RECETARIO_JOB_RUNNER="thread"
$env:RECETARIO_LLM_PROVIDER="opencode"
$env:RECETARIO_OPENCODE_MODEL="opencode/deepseek-v4.1-flash-free"
..\.venv\Scripts\python.exe -m uvicorn app.asgi:app --host 0.0.0.0 --port 8000
```

El frontend de Docker (`http://localhost:3000`) sigue funcionando porque llama a
`http://localhost:8000`. Si cambiaste `POSTGRES_PASSWORD`, ajusta la URL.

### 4. Arrancar el frontend

En otra terminal:

```powershell
cd frontend
npm install
cmd /c "npm run dev"
```

Abrir <http://localhost:3000>. La URL de la API se configura con
`NEXT_PUBLIC_API_URL` (por defecto `http://127.0.0.1:8000`); hay una plantilla
en `frontend/.env.local.example`.

### 5. Probar el flujo

1. `/importar`: pegar la URL de un video (se lee su descripción) o pegar la
   descripción a mano; seguir el estado del trabajo.
2. `/recetas/[id]`: revisar, aprobar, editar, añadir foto o enlace de video,
   imprimir y exportar.
3. `/nueva`: escribir una receta desde cero con foto y video opcionales.

### Uso desde la CLI

```powershell
# Normalizar un ingrediente
python -m app.cli parse "1 1/2 tazas de harina integral"

# Ver el contexto (la descripción) que se enviaría al modelo, sin llamarlo
python -m app.cli ingest --description-file fixtures\caption_01.txt --dry-run

# Extraer una receta a JSON desde la descripción pegada
python -m app.cli ingest --description-file fixtures\caption_01.txt --out receta.json

# Desde una URL: solo se leen metadatos y descripción (requiere yt-dlp)
python -m app.cli ingest --url https://vm.tiktok.com/XXXX/
```

`--caption-file` sigue funcionando como alias de `--description-file`. La CLI
imprime la traza en `stderr`; en la API, la misma traza viaja en `JobOut.events`.

### Endpoints principales

- Documentación interactiva: <http://127.0.0.1:8000/docs>
- Recetas: `GET/POST /api/v1/recipes` · `GET/PATCH/DELETE /api/v1/recipes/{id}`
- Foto: `PUT /api/v1/recipes/{id}/image` (cuerpo binario) · `DELETE /api/v1/recipes/{id}/image`
- Medios: `GET /media/recipes/{archivo}`
- Exportación: `GET /api/v1/recipes/{id}/export?format=jsonld|md|pdf`
- Trabajos: `POST /api/v1/jobs` · `GET /api/v1/jobs/{id}` · `POST /api/v1/jobs/{id}/retry` · `POST /api/v1/jobs/{id}/cancel`
- Traza del trabajo: `GET /api/v1/jobs/{id}` devuelve `events` con paso,
  herramienta, entrada, salida, duración, costo y error.

La foto se envía como cuerpo binario con el `Content-Type` de la imagen (no
multipart). El backend valida la firma del archivo, no solo la extensión.

### Páginas del libro

| Ruta | Qué hace |
| --- | --- |
| `/` | Estantería: búsqueda, filtros y tarjetas con portada |
| `/recetas/[id]` | Libro abierto: foto, ingredientes a la izquierda, pasos a la derecha; editar, aprobar, imprimir y exportar |
| `/nueva` | Alta manual de una receta con foto y video opcionales |
| `/importar` | Leer la descripción de un video o pegarla a mano y seguir el estado del trabajo |

La verificación se hace con:

```powershell
cd frontend
cmd /c "npm run lint"
cmd /c "npm run typecheck"
cmd /c "npm run build"
cmd /c "npm run e2e"
```

`npm run e2e` levanta la API real con un LLM simulado y el frontend, y ejecuta
los dos flujos de Playwright: alta manual/edición/PDF/búsqueda e ingesta
simulada con revisión y aprobación. En CI corre con Chromium.

## Arranque con Docker

La forma reproducible de levantar todo (Postgres + pgvector, Redis, API, worker
de Celery y frontend) es Docker Compose.

### 1. Requisitos

- Docker Desktop con el motor Linux en marcha.
- Un proveedor LLM con llave. La imagen **no** incluye OpenCode, así que dentro
  de Docker se usa el adaptador compatible con OpenAI.

### 2. Configuración (una sola vez)

```powershell
Copy-Item .env.example .env
# Edita .env y define, como mínimo:
#   RECETARIO_LLM_PROVIDER=openai
#   RECETARIO_LLM_API_KEY=sk-...
#   RECETARIO_LLM_MODEL=gpt-4o-mini
```

Compose lee `.env` si existe (`required: false`), así que sin llave la API y el
libro arrancan igual: solo la extracción desde URL quedará sin LLM.

### 3. Levantar

```powershell
docker compose up --build -d
docker compose ps
```

| Servicio | URL / comprobación |
| --- | --- |
| Libro | <http://localhost:3000> |
| API | <http://localhost:8000> |
| Salud | <http://localhost:8000/health> |
| OpenAPI | <http://localhost:8000/docs> |
| Postgres | `localhost:${POSTGRES_PORT}` (por defecto `5432`; usuario `recetario`) |
| Redis | `localhost:6379` |

El primer arranque tarda lo que tarda en construir las imágenes; ya no descarga
modelos de transcripción ni instala OCR. Las fotos se guardan en
`data/media/recipes` (volumen `./data:/app/data`), así que sobreviven a
`docker compose down`.

### Si Docker no levanta `db` o la API dice `failed to resolve host 'db'`

Suele ser que el puerto **5432 del host ya está ocupado** (por ejemplo, un
PostgreSQL instalado en Windows). Compose no puede publicar `127.0.0.1:5432` y
el contenedor `db` no arranca; como consecuencia, `api` y `worker` fallan al
buscar el host `db`.

Comprueba quién ocupa el puerto:

```powershell
Get-NetTCPConnection -LocalPort 5432 -State Listen
netsh interface ipv4 show excludedportrange protocol=tcp
```

Elige un puerto libre y añádelo a `.env` (la API y el worker dentro de Docker
siguen usando `db:5432`; solo cambia el puerto del host):

```dotenv
POSTGRES_PORT=5434
```

Después recrea los servicios:

```powershell
docker compose up -d
docker compose ps
```

### 4. Comprobar el worker y los datos

```powershell
docker compose logs -f worker
docker compose exec db psql -U recetario -d recetario -c "\dt"
```

Los trabajos se encolan en Redis (`RECETARIO_JOB_RUNNER=celery`) y el worker
ejecuta el mismo `process_job` que en local. Los reintentos automáticos solo
aplican a errores transitorios (`descarga_bloqueada`, `error_interno`), con
espera exponencial 5 s → 10 s → 20 s y tope de 3 intentos.

### 5. Detener

```powershell
docker compose down          # conserva los volúmenes
docker compose down -v       # borra Postgres, Redis, las recetas y las fotos
```

### Diferencias con el arranque local

| Aspecto | Local | Docker |
| --- | --- | --- |
| Base de datos | SQLite (`backend/data/recetario.db`) | Postgres 16 + pgvector |
| Cola | Hilos (`thread`) | Celery + Redis |
| LLM | OpenCode local o API | API compatible con OpenAI |
| Fotos | `backend/data/media` | `/app/data/media` (volumen) |

### Si aparece «falta RECETARIO_LLM_API_KEY»

No es una caída del servidor: el trabajo no tiene proveedor de LLM configurado.
La imagen Docker no incluye OpenCode, así que Compose usa `openai` por defecto.
Hay tres caminos:

**1. Créditos de OpenCode Console** (recomendado si ya los tienes). Consigue la
API key en <https://opencode.ai/console> y edita `.env`:

```dotenv
RECETARIO_LLM_API_KEY=tu-llave-de-console
RECETARIO_LLM_BASE_URL=https://opencode.ai/inference/openai/v1
RECETARIO_LLM_MODEL=deepseek-v4.1-flash
```

Si Console responde `402 ... balance is empty`, la llave es válida pero la cuenta
no tiene saldo. Añade créditos en <https://opencode.ai/console> o usa los modelos
gratuitos con el backend local (sección «Modelos gratuitos de OpenCode»).

Los modelos gratuitos `opencode/*-free` son otra cosa: solo funcionan dentro del
CLI de OpenCode y tienen su propia cuota. Los créditos de Console se usan con su
API key y el endpoint compatible con OpenAI, también desde Docker.

**2. OpenRouter u otro proveedor compatible con OpenAI**:

```dotenv
RECETARIO_LLM_API_KEY=tu-llave-de-openrouter
RECETARIO_LLM_BASE_URL=https://openrouter.ai/api/v1
RECETARIO_LLM_MODEL=openai/gpt-4o-mini
```

Si OpenRouter devuelve `402 Insufficient credits`, la llave es válida pero esa
cuenta no tiene saldo; añade créditos o usa otra llave.

**3. Un servidor local** (Ollama, LM Studio, vLLM): apunta
`RECETARIO_LLM_BASE_URL` a su URL y usa cualquier valor no vacío como llave.

Después de editar `.env`, recrea la API y el worker y pulsa **Reintentar** en
`/importar`:

```powershell
docker compose up -d --force-recreate api worker
```

En local, sin Docker, el proveedor por defecto es OpenCode y no necesita llave.
Si su cuota gratuita está agotada verás `provider.free-limit`: espera un rato,
cambia de modelo o configura una API compatible con OpenAI.

## Arquitectura

```
backend/app/
├── domain/        esquema, unidades, confianza, reglas y contenido (descripción)
├── ports/         interfaces (extractor de metadatos, LLM)
├── adapters/      yt-dlp (metadatos), OpenCode, OpenAI, entrada manual
├── pipeline/      extracción con reintentos y validación
├── db/            modelos SQLAlchemy y repositorio
├── jobs/          trabajos, etapas, traza, runner en hilos y Celery
├── api/           routers, esquemas HTTP y exportación
├── media.py       guardado y servido de fotos
└── cli.py         interfaz de línea de comandos

frontend/
├── app/           rutas (estantería, receta, nueva, importar)
├── components/    libro, formulario, tarjetas, iconos
├── e2e/           pruebas de Playwright
└── lib/           cliente de API, tipos y formato
```

La regla es simple: el dominio no conoce adaptadores. Cambiar de proveedor es
configuración, no código.

## Límites conocidos

- Los modelos gratuitos de OpenCode solo funcionan desde OpenCode y tienen cuota;
  el adaptador informa `provider.free-limit` con el tiempo de espera.
- `yt-dlp` puede romperse cuando TikTok cambia su sitio; por eso existe la
  entrada manual (pegar la descripción) y las fixtures para pruebas.
- Solo se lee la descripción pública. Si un video no trae ingredientes ni pasos
  escritos, hay que pegar el texto a mano: el proyecto ya no transcribe audio ni
  lee texto en pantalla.
- Las fotos se guardan en disco local y se sirven desde la misma API; no hay CDN
  ni copia de seguridad automática.
- El recetario es de uso personal y un solo usuario.
- No se descargan, guardan ni republican los videos.

## Aviso legal

Proyecto de uso personal. Se respetan los términos de TikTok y los derechos de
los autores: se cita siempre al autor y la fuente, y solo se leen los metadatos y
la descripción pública del video. El enlace del video se guarda como referencia,
nunca el archivo.

## Documentación

- [`docs/FASES.md`](docs/FASES.md): fases, estado y criterios de aceptación.
- [`docs/adr/`](docs/adr/): decisiones de arquitectura.
