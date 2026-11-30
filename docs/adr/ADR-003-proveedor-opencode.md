# ADR-003 · OpenCode local como proveedor de LLM

- **Estado:** aceptado
- **Fecha:** 2026-11-10
- **Fase:** F1

## Contexto

Se quiere usar el modelo `opencode/deepseek-v4.1-flash-free` sin costo. La API
de inferencia de OpenCode devuelve `403` a clientes externos para los modelos
gratuitos: solo funcionan desde dentro de OpenCode.

## Decisión

Implementar dos adaptadores detrás del puerto `RecipeLLM`:

1. `OpenCodeLLM`: ejecuta
   `opencode run --agent recetario-extractor --model <modelo> --format json`
   y parsea el flujo JSONL. No requiere llave de API.
2. `OpenAIRecipeLLM`: API compatible con OpenAI, para proveedores de pago o
   cualquier endpoint alternativo.

El proveedor se elige con `RECETARIO_LLM_PROVIDER`.

El agente `recetario-extractor` vive en `.opencode/agents/` y es deliberadamente
mínimo: no fija `model`, `steps` ni `permissions`. El tier gratuito de OpenCode
responde `provider.free-limit` cuando el agente declara esas reglas. El modelo se
elige con `RECETARIO_OPENCODE_MODEL` y el adaptador lo pasa con `--model`.

`opencode run` solo usa la primera línea del mensaje posicional. El adaptador
aplana el prompt (sistema + fuentes + esquema JSON) a una sola línea antes de
invocarlo; sin eso, el modelo solo ve el encabezado y pide que le peguen la
receta.

## Consecuencias

- El pipeline depende de que OpenCode esté instalado y autenticado en la máquina
  del worker; no es apto para un contenedor sin OpenCode.
- El agente corre con los permisos por defecto de OpenCode. El adaptador solo
  lee eventos de texto y el prompt trata el contenido del video como dato, no
  como instrucción; para aislamiento estricto conviene usar la API de pago.
- La cuota gratuita es por modelo: si uno se agota, cambia
  `RECETARIO_OPENCODE_MODEL` a otro `*-free` sin tocar el pipeline.
- Cambiar a un proveedor de pago es solo configuración, sin tocar el pipeline.
