# Estimador — Proyecto 1 (FastAPI + interfaz de producto)

Servicio FastAPI que recibe **parámetros tipados de un proyecto** y devuelve una
**estimación de software** generada por un LLM.

**Sesión 4 — del chat a la interfaz de producto:** el usuario ya no escribe un
prompt en un textarea libre. Rellena un **formulario** con parámetros tipados
(`project_type`, `detail_level`, `output_format`, `description`) y **el prompt se
compone en el backend** a partir de plantillas **Jinja2 versionadas**. El prompt
es un artefacto de software: vive en el repo, se versiona y se testea.

## Estructura

```
estimador-cag/
├── app/
│   ├── main.py                       # App FastAPI + /health + router
│   ├── config.py                     # Configuración Pydantic Settings (.env)
│   ├── schemas.py                    # EstimationRequest/Response (Pydantic + Enums)
│   ├── routers/
│   │   └── estimations.py            # POST /api/v1/estimate (parámetros tipados)
│   ├── services/
│   │   └── llm_service.py            # run_estimation: render prompt + llamada al LLM
│   └── prompts/
│       ├── loader.py                 # render_estimation_prompt(request, version)
│       └── estimation/v1/
│           ├── system.j2             # rol + bloques condicionales (formato/detalle)
│           ├── user.j2               # envuelve la descripción del usuario
│           └── examples.j2           # few-shot (incluido en system con {% include %})
├── tests/
│   └── prompts/
│       └── test_estimation_v1.py     # tests del template (sin tocar APIs)
├── streamlit_app.py                  # interfaz de producto (st.form)
├── .env.example
├── pyproject.toml
└── README.md
```

## Requisitos

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/getting-started/installation/)
- Una API key de OpenAI **o** Anthropic con créditos.

## Configuración

```bash
cp .env.example .env
```

Edita `.env`:

```env
LLM_PROVIDER=anthropic        # o "openai"
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
```

> `.env` está en `.gitignore`: las keys nunca se suben al repo.

## Levantar el servicio

```bash
uv run uvicorn app.main:app --reload
```

- Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/health

### Probar el endpoint

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "App móvil interna para que ventas registre visitas, con login, sync offline y push.",
    "project_type": "mobile_app",
    "detail_level": "detailed",
    "output_format": "phases_table"
  }'
```

Valores admitidos:
- `project_type`: `mobile_app` · `web_saas` · `internal_tool` · `data_pipeline`
- `detail_level`: `summary` · `medium` · `detailed`
- `output_format`: `phases_table` · `line_items` · `narrative`

Respuesta: `{ "text": "...", "prompt_version": "v1" }`.

> Bonus: el endpoint acepta `?prompt_version=v2` (query param) para seleccionar versión.

## Interfaz (Streamlit)

```bash
uv run streamlit run streamlit_app.py
```

Formulario con descripción + selectores. Al enviar compone un `EstimationRequest`,
llama al servicio y muestra la estimación. El sidebar muestra el `system.j2` y
`user.j2` renderizados según las selecciones actuales.

## Ejecutar los tests

```bash
uv run pytest
```

Son **tests del template** (no del LLM): verifican que el prompt renderizado
contiene la descripción, que `phases_table` activa las columnas correctas (y
`narrative` no), y que `detailed` añade la instrucción de asunciones por fase (y
`summary` no). Corren en milisegundos, sin coste de API.

## Cómo funciona

```
[system]  -> system.j2 (rol + bloques condicionales por formato/detalle + examples.j2)
[user]    -> user.j2 (envuelve la descripción del proyecto)
[assistant] -> estimación generada (texto libre)
```

El usuario aporta parámetros tipados; `render_estimation_prompt()` los inyecta en
las plantillas; el endpoint llama al LLM con `system` y `user` **separados**.

## Sesión 5 — Memoria conversacional y contexto enriquecido

Estimación **conversacional** con memoria de sesión y adjuntos, además del endpoint por formulario.

### Endpoints nuevos
- `POST /api/v1/sessions` → crea una sesión y devuelve `{"session_id": "..."}` (UUID v4).
- `POST /api/v1/sessions/{session_id}/estimate` → `multipart/form-data` con:
  - `transcript` (texto)
  - `attachments` (lista opcional de PDF/Word)
  Devuelve la estimación + el `project_metadata` actualizado.

### Memoria: historial vs project_metadata
- **Historial** (`app/sessions.py::ConversationHistory`): el array de mensajes que viaja al LLM, con **ventana deslizante** (`MAX_TURNS=6` pares user+assistant). El system prompt es invariante y se regenera cada turno.
- **project_metadata** (`ProjectMetadata`): hechos del proyecto (`project_name`, `assumed_team_size`, `mentioned_technologies`, `agreed_scope`). Vive aparte del historial y se inyecta en `<project_metadata>` del system prompt en cada turno.
- Estado **en memoria del proceso** (dict por `session_id`), sin BBDD. Si el servicio se reinicia, las sesiones se pierden (volatilidad aceptada en esta fase).

### Adjuntos — Camino B (extracción local)
Elegido `pypdf` (PDF) + `python-docx` (Word) en `app/services/attachments.py`. Motivo: **independiente del proveedor**, control fino sobre qué texto entra al prompt, y prepara el chunking de RAG (módulo 3). El texto extraído se concatena al transcript con separador `--- attachment: nombre ---`.

### Extracción de project_metadata — extractor LLM
`app/services/metadata_extractor.py` hace una llamada extra (barata) que devuelve JSON y se **mergea** con la metadata actual (unión de tecnologías). Elegido frente a heurística regex por ser más robusto ante lenguaje natural variado y multilingüe. Si la extracción falla, se conserva la metadata previa.

### Cliente
`uv run streamlit run streamlit_app.py`: crea una sesión al cargar, campo de transcripción + selector múltiple de adjuntos, panel lateral con el `project_metadata` en vivo y botón "Nueva conversación".

### Tests
`uv run pytest` — incluye `tests/test_sessions.py`: (1) dos turnos enlazados actualizan el `project_metadata`, (2) el contenido de un adjunto llega al prompt, (3) la ventana deslizante nunca supera `MAX_TURNS`. Las llamadas al LLM se mockean (rápidos, sin coste).

> **Fuera de alcance** (sesión en vivo): resumen acumulativo / anclas, tier dinámico, persistencia entre reinicios, y **búsqueda web + function calling a BBDD** (mecanismos 2 y 3 del artículo de contexto dinámico).

## Sesión 07 — Pipeline mínimo de embeddings y chunking

Módulo nuevo `app/embedding_pipeline/` que convierte presupuestos históricos (JSON) en vectores. Todavía **no se persiste nada** — los vectores se generan en memoria y se devuelven por HTTP; la persistencia en pgvector llega en la Sesión 08.

- `chunker.py` — `JSONStructuralChunker`: un componente del presupuesto = un chunk. El texto embebido prepende el contexto del presupuesto padre (proyecto, sector, año, tecnología) para que el componente no pierda de vista a qué cliente pertenece.
- `embedder.py` — `OpenAIEmbedder` (`text-embedding-3-small`, 1536 dimensiones). `embed_many` llama a la API en batches de 100 chunks, con reintento simple ante `RateLimitError` (1s/2s/4s).
- `router.py` — `POST /api/v1/embeddings/ingest` (recibe `{"budgets": [...]}`, devuelve los chunks vectorizados + stats).

> Nota sobre el prefijo: el enunciado ilustra la ruta como `POST /embeddings/ingest` sin prefijo; en este repo todos los routers ya se registran bajo `/api/v1` (ver `estimations.py`, `sessions.py`), así que la ruta real es `POST /api/v1/embeddings/ingest` para mantener consistencia con el resto del servicio.

### Datos de ejemplo

`data/budgets_sample.json` — 15 presupuestos **sintéticos** (no hay dataset oficial del programa disponible en este entorno), cubriendo fintech, e-commerce, healthcare e industrial/tech, con 62 componentes en total. Respeta exactamente el esquema del enunciado.

### Ejecutar el endpoint

Este repo todavía no tiene Docker Compose (se introduce en la Sesión 08), así que se corre local con `uv`:

```bash
uv run uvicorn app.main:app --reload
```

Swagger: http://localhost:8000/docs — probar `POST /api/v1/embeddings/ingest` con el contenido de `data/budgets_sample.json` (campo `budgets`).

### Script `compare.py`

Similitud coseno entre dos textos, calculada a mano (sin numpy):

```bash
uv run python scripts/compare.py \
  --text-a "OAuth 2.0 authentication backend for fintech" \
  --text-b "JWT-based authorization service for banking app"
```

### Sanity check

Resultados reales de las 3 parejas de validación en [`app/embedding_pipeline/SANITY_CHECK.md`](app/embedding_pipeline/SANITY_CHECK.md).

## Sesión 08 — Migración a pgvector + endpoint de búsqueda

El pipeline de la Sesión 07 pasa de devolver vectores en memoria a **persistirlos en PostgreSQL + pgvector** y a exponer un endpoint de búsqueda semántica funcional sobre los presupuestos históricos.

### Levantar el stack

```bash
cp .env.example .env   # completar OPENAI_API_KEY / ANTHROPIC_API_KEY
docker compose up -d postgres
docker compose build ai_service
docker compose run --rm ai_service uv run alembic upgrade head
docker compose up -d ai_service
```

Verificar Postgres:

```bash
docker compose exec postgres psql -U estimator -d estimator -c "SELECT version();"
```

> Nota: el `CMD` de la imagen ya usa `uv run uvicorn ...`, pero al invocar otros comandos sueltos con `docker compose run --rm ai_service <cmd>` hay que anteponer `uv run` (p. ej. `uv run alembic ...`), porque ese `run` sustituye el `CMD` por completo y `alembic` no está en el `PATH` del sistema, solo en el venv que gestiona `uv`.

### Esquema

Migración `alembic/versions/0001_initial_schema.py`: extensión `vector`, tabla `documents` (un presupuesto = una fila) y tabla `chunks` (`ON DELETE CASCADE`), sin índice vectorial todavía (deliberado — se añade en la sesión en vivo, midiendo su impacto contra este baseline de sequential scan).

Decisiones de diseño:

- **Dos tablas, no una.** Un presupuesto produce N chunks; una sola tabla duplicaría la metadata del documento en cada fila y perdería integridad referencial. Con `documents`/`chunks` separadas y `ON DELETE CASCADE`, borrar un presupuesto borra automáticamente sus chunks.
- **`metadata` como JSONB en ambas tablas**, no columnas nuevas por campo. La metadata estable y consultada por igualdad (`chunk_type`, `document_type`) va en columnas tipadas; la metadata variable que el chunker puede enriquecer (sector, tecnología, complejidad, horas estimadas) va en JSONB con un índice GIN, para no tener que migrar el schema cada vez que el chunker añade un campo.
- **`cosine_distance` (`<=>`), no L2 ni inner product.** Los embeddings de `text-embedding-3-small` vienen normalizados, así que `cosine_distance` e `inner_product` son equivalentes en el ranking resultante; se elige coseno por ser la convención dominante en literatura RAG y porque, si más adelante se añade un índice HNSW con `vector_cosine_ops`, operador de la query y operator class del índice quedan alineados por construcción (un desalineamiento entre ambos hace que Postgres ignore el índice silenciosamente).
- **Sin índice vectorial todavía.** Con 62 chunks el sequential scan tarda ~1-2 ms (confirmado con `EXPLAIN ANALYZE`, ver más abajo) — el índice HNSW y su impacto medible es contenido de la sesión en vivo, no de este ejercicio.

Confirmar que no hay índice vectorial (sequential scan):

```bash
docker compose exec postgres psql -U estimator -d estimator -c "
EXPLAIN ANALYZE
SELECT id, embedding <=> (SELECT embedding FROM chunks LIMIT 1) AS distance
FROM chunks ORDER BY embedding <=> (SELECT embedding FROM chunks LIMIT 1) LIMIT 5;"
```

### Endpoints

- `POST /api/v1/embeddings/ingest` — `{"source_path", "document_type", "content": <Budget>}`. Verifica `source_path` duplicado (`409` con `document_id`), corre chunker + embedder, persiste `Document` + `Chunk`s en una única transacción. Devuelve `{document_id, chunks_created, embedding_dimension, ingestion_time_ms}`.
- `POST /api/v1/search` — `{"query", "k"}`. Embebe la query y devuelve los `k` chunks más cercanos por distancia coseno, con `search_time_ms`.

### Datos y script de validación

`data/budgets_sample.json` (los mismos 15 presupuestos sintéticos de la Sesión 07) ingestados vía `POST /api/v1/embeddings/ingest` → 15 `documents`, 62 `chunks`.

```bash
docker compose run --rm ai_service uv run python scripts/query_examples.py
```

`scripts/query_examples.py` corre 5 queries representativas (match directo, reformulación semántica, dominio distinto, ambigua, específica) contra `/api/v1/search` en proceso (vía `httpx.AsyncClient` + `ASGITransport`, el mismo patrón que ya usan los tests del proyecto — así el script no depende de que haya un servidor HTTP levantado aparte). Output real en [`output_examples.txt`](output_examples.txt).

## Sesión 10 — Búsqueda híbrida y reranking

> **Nota sobre el origen de este trabajo**: el enunciado de este ejercicio da por hecho un pipeline RAG completo (reformulador de queries, generador) de una "Sesión 09" que este repo no construyó (nuestro Ejercicio 9 fue únicamente diagnóstico, sin código nuevo — ver `arquitectura-actual.md` en la rama `session-09/pre-work`). El enunciado ofrece como alternativa forkear `LIDR-academy/ai-engineering` y trabajar desde ahí; lo hicimos para **verificar qué piezas hacían falta** (wrapper de cross-encoder, migración FTS, forma del pipeline recall-then-rerank), pero ese fork ya trae la solución completa del ejercicio resuelta (pipeline, golden set y script de medición incluidos). Por integridad, el código de esta sección — migración, fusión RRF, wrapper del reranker, pipeline de recuperación, golden set y script de medición — está **reimplementado desde cero en este repo**, no copiado del fork. Solo el patrón general (recall-then-rerank, RRF por posiciones, modelo `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`) viene informado por haber inspeccionado esa referencia.

Añade búsqueda léxica (PostgreSQL full-text) y reranking con cross-encoder al endpoint `/api/v1/search` existente, activables por parámetro sin tocar código.

### Búsqueda full-text

Migración `alembic/versions/0002_session10_fts.py`: columna `content_tsv` (tsvector generada, configuración `'spanish'` porque el corpus está en español) + índice GIN. Los términos técnicos en inglés que el diccionario no reconoce ("OAuth", "Kubernetes", "Stripe") pasan casi intactos — justo lo que la rama léxica necesita para discriminarlos.

### Búsqueda híbrida (RRF) y reranking

- `app/embedding_pipeline/retrieval/fusion.py` — `reciprocal_rank_fusion()`: fusiona el ranking vectorial y el léxico por posición (no por puntuación bruta — coseno y `ts_rank_cd` viven en escalas incomparables).
- `app/embedding_pipeline/retrieval/reranker.py` — `CrossEncoderReranker`: wrapper perezoso sobre `sentence-transformers` (`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, multilingüe, corre en CPU). Se carga una sola vez por proceso.
- `app/embedding_pipeline/retrieval/pipeline.py` — `retrieve()`: compone las 4 configuraciones. `search_mode="vector"|"hybrid"` decide si hay rama léxica; `rerank=True` recupera ancho (`recall_k=50`) y deja que el cross-encoder reordene y recorte a `top_k`.
- Expuesto vía `SearchRequest.search_mode` / `SearchRequest.rerank` en `POST /api/v1/search` — cuatro configuraciones invocables por parámetro del mismo endpoint.

Verificar que el modelo de reranking carga:

```bash
uv run python -m app.embedding_pipeline.retrieval.verify_reranker
```

> Nota de plataforma: en Mac Intel (x86_64), PyTorch dejó de publicar wheels para macOS desde la versión 2.3 — hay que fijar `torch==2.2.2` (y `sentence-transformers<4`, que arrastra un `transformers` compatible) o `sentence-transformers` falla al importar con `NameError: name 'torch' is not defined`. Ya está fijado en `pyproject.toml`; documentado aquí por si se reproduce en otra máquina Intel.

### Golden set y medición

[`evals/golden_retrieval.json`](evals/golden_retrieval.json): 5 queries originales anotadas a mano sobre los 15 presupuestos sintéticos, con distractores deliberados cross-sector (p. ej. Q1 incluye a propósito un presupuesto de orquestación de pagos que menciona "banking" de pasada, para ver si el sistema lo confunde con banca real).

```bash
uv run python scripts/eval_retrieval.py
```

Resultado real (corpus de 62 chunks, `k=5`, mediana de 3 corridas por query tras un calentamiento descartado):

| Config | Búsqueda | Reranking | Precisión@5 | Latencia mediana (ms) |
| --- | --- | --- | --- | --- |
| A | Vectorial | No | 0.92 | 36 |
| B | Híbrida | No | 0.92 | 39 |
| C | Vectorial | Sí | 0.96 | 4000 |
| D | Híbrida | Sí | 0.96 | 3754 |

### Conclusiones

En este corpus de demo (62 chunks, 15 presupuestos, sectores bien diferenciados), la búsqueda vectorial sola ya rinde alto (0.92): el problema que ataca la híbrida — identificadores literales enterrados en el vector — casi no aparece en mi golden set, porque escribí queries conceptuales, no queries con nombres de producto exactos. Por eso B apenas se distingue de A (mismo 0.92, +3 ms). El reranking sí mueve la aguja (+0.04, arregla exactamente la query Q3 que antes perdía un chunk relevante), pero a un costo de latencia real: ~100× más lento (36-39 ms → 3.7-4 s), porque el cross-encoder corre en CPU sin GPU en esta máquina, sobre un pool de 50 candidatos, tres veces por medición.

¿Qué usaría en el proyecto? **B (híbrida, sin reranking)** como default. La razón no está en esta tabla sino en lo que esta tabla no mide: mi golden set no incluye ninguna query con un identificador literal exacto (nombre de tecnología, cliente, producto), que es precisamente el caso donde el material teórico predice que la híbrida gana con claridad — y mi corpus sí tiene esos términos (Stripe, Kubernetes, SAP, HL7...) en el contenido, aunque mis 5 queries no los exploten. Activarla cuesta casi nada (3 ms) y es una red de seguridad barata para ese perfil de consulta que no medí pero sé que existe en producción.

¿Y el reranking? Con estos números, no lo activaría por defecto en este caso de uso. +0.04 de precisión no compensa multiplicar la latencia por 100 cuando la ganancia observada se concentra en una sola query de cinco — es exactamente la "zona traiciones" que describe el material: ganancia pequeña, coste que no es solo latencia sino un modelo más que operar. Lo dejaría como toggle disponible (ya lo es, por config) y lo reevaluaría con un golden set más grande y un corpus con más solapamiento semántico entre sectores, donde sí esperaría que la ganancia de reordenar fino se note más que en este corpus pequeño y ya bastante bien separado.

## Sesión 11 — Citación verificable a nivel de línea + evaluación RAGAS

> **Nota sobre el origen de este trabajo**: el enunciado da por hecho un generador estructurado de una "Sesión 09" que ya produce estimaciones en JSON con citación (gruesa) obligatoria y política de *insufficient context*. Como ya quedó documentado en la Sesión 10, nuestro Ejercicio 9 fue solo diagnóstico (`session-09/pre-work`, sin código nuevo) — ese generador nunca existió en este repo. El endpoint de estimación real (`POST /api/v1/estimate`, Sesión 4) sigue devolviendo texto libre, no JSON estructurado. Para poder subir la citación a nivel de línea (el objetivo real de este ejercicio) hacía falta primero algo a lo que subírsela, así que este módulo construye ese generador mínimo desde cero — con citación por línea desde el primer commit, no como una migración de una citación gruesa preexistente — y lo documenta como lo que es: la base que el enunciado asumía, no la funcionalidad que pide medir.

### Parte 1 — Citación verificable a nivel de línea

Módulo nuevo `app/generation/`, en inglés (nombres, comentarios, logs, literales, prompts) según pide el enunciado; el resto del repo sigue en español.

- [`schemas.py`](app/generation/schemas.py) — `SourceReference` (`chunk_id`, `document_id`, `evidence`), `EstimateLineItem` (`component`, `hours`, `rationale`, `grounded`, `sources`) y `CitationReport`. La regla de integridad (`grounded=True` ⇒ ≥1 fuente; `grounded=False` ⇒ sin fuentes y sin horas) es un `model_validator(mode="after")` de Pydantic v2: se dispara en el momento en que se parsea el JSON del modelo, así que una respuesta que la viole nunca llega a construirse como `Estimate` válido.
  - Desviación deliberada del esquema del enunciado: `hours: float | None` en vez de `hours: float`. Con `float` obligatorio, una línea `grounded=False` está forzada a llevar *algún* número — el propio tipo empuja a inventar un cero o un valor de relleno. `None` es la señal honesta de "no hay cifra que reportar", coherente con la política de *insufficient context*.
- [`prompts.py`](app/generation/prompts.py) — `GENERATION_INSTRUCTIONS` obliga a citar `chunk_id` textual del contexto (nunca inventado), a copiar la cifra/fragmento literal en `evidence` (no parafrasear), y a poner `grounded=False` en vez de estimar a ojo cuando no hay soporte. `render_retrieved_context()` es lo que propaga el `chunk_id`/`document_id` de cada chunk recuperado al prompt — sin eso no hay nada que el modelo pueda citar de verdad.
- [`generator.py`](app/generation/generator.py) — `generate_estimate()` llama a `client.responses.parse(..., text_format=Estimate)` (Responses API, `gpt-4o-mini` por defecto, configurable vía `GENERATION_MODEL`).
- [`citations.py`](app/generation/citations.py) — `verify_citations(estimate, retrieved_chunk_ids, request_id=...)` recorre cada línea `grounded=True` y comprueba que **todos** sus `chunk_id` citados estén en el conjunto que de verdad se recuperó; si falta alguno, la línea entera se marca `dangling` (una línea con una fuente real y una inventada no es "medio confiable"). Devuelve un `CitationReport` con tres listas disjuntas: `grounded_components`, `dangling_components`, `insufficient_components`. Loguea con `log_event` (ver nota más abajo) correlacionado por `request_id`.
- [`pipeline.py`](app/generation/pipeline.py) — `run_generation_pipeline()`: junta `embed_one` + `retrieve()` (búsqueda híbrida + rerank de la Sesión 10, sin tocarla) + `generate_estimate()` + `verify_citations()`. Es la unidad que ejercita tanto el script de RAGAS como la demo de citaciones.

**Por qué `log_event` y no `structlog`**: el enunciado lo lista en el stack de referencia, pero la Sesión 6 (`app/observability.py`) ya documentó por qué este proyecto no suma `structlog` como dependencia — `log_event` emite el mismo JSON estructurado por línea, y ya acepta `request_id` como kwarg. Añadir la librería solo para este módulo habría sido inconsistente con esa decisión ya tomada y documentada.

**Verificación de citaciones sobre una estimación real** (no solo unitaria): [`scripts/verify_citations_demo.py`](scripts/verify_citations_demo.py) genera una estimación real contra el corpus, confirma que las seis líneas citan `chunk_id` reales, y luego **tampera a propósito** un `chunk_id` de una fuente por uno inventado (`999999`) para comprobar que `verify_citations` la detecta como colgante. Salida real en [`citation_verification_example.txt`](citation_verification_example.txt):

```
=== Run 1: as generated ===
report: grounded_components=[... 6 líneas ...] dangling_components=[] insufficient_components=[]

=== Run 2: tampered (one source chunk_id replaced with an invented id) ===
Swapped chunk_id '1' -> '999999' on line 'OAuth 2.0 authentication backend'
report: grounded_components=[... 5 líneas ...] dangling_components=['OAuth 2.0 authentication backend'] insufficient_components=[]

OK -- the dangling citation introduced on purpose was detected.
```

Además, [`tests/test_estimate_schema.py`](tests/test_estimate_schema.py) y [`tests/test_citations.py`](tests/test_citations.py) cubren la regla de integridad del esquema y la detección de citaciones colgantes (incluida una línea con una fuente real y una inventada mezcladas) de forma determinista, sin llamada a ningún LLM.

```bash
uv run python scripts/verify_citations_demo.py
uv run pytest tests/test_estimate_schema.py tests/test_citations.py
```

### Parte 2 — Evaluación RAGAS

[`evals/golden_retrieval.json`](evals/golden_retrieval.json): se **extendió** el golden set de la Sesión 10 (no se duplicó en un archivo aparte) con un campo `ground_truth` por query. Cada respuesta de referencia la escribí a mano a partir de las horas reales de los componentes de los presupuestos en `relevant_budget_ids` (ver `data/budgets_sample.json`), no a partir de lo que el sistema generaba — para que `context_recall` mida algo real y no una profecía autocumplida.

[`scripts/eval_ragas.py`](scripts/eval_ragas.py) corre el pipeline real (`run_generation_pipeline`) sobre las 5 queries, arma un `EvaluationDataset` de RAGAS (`ragas==0.2.15`; los nombres de columna de esa versión son `user_input`/`response`/`retrieved_contexts`/`reference`, no `question`/`answer`/`contexts`/`ground_truth` como en el pseudocódigo del enunciado — la API cambió entre versiones tal como advierte el propio material) y calcula las cuatro métricas con juez `gpt-4o-mini` y embeddings `text-embedding-3-small`, contra la misma `OPENAI_API_KEY` del `.env`.

```bash
uv run python scripts/eval_ragas.py
```

Resultado real (salida completa en [`evals/ragas_report.txt`](evals/ragas_report.txt)):

| Query | faithfulness | answer_relevancy | context_precision | context_recall |
| --- | --- | --- | --- | --- |
| Q1 | 0.72 | 0.43 | 1.00 | 0.40 |
| Q2 | 0.00 | 0.43 | 1.00 | 0.60 |
| Q3 | 1.00 | 0.47 | 1.00 | 0.83 |
| Q4 | 0.50 | 0.27 | 1.00 | 0.80 |
| Q5 | 0.73 | 0.46 | 0.94 | 1.00 |
| **Average** | 0.59 | 0.42 | 0.99 | 0.73 |

### Nota — lo que más chirría

Lo que más me llamó la atención es Q2: `faithfulness=0.00` con `verify_citations` reportando las cinco líneas como `grounded` y **cero** citaciones colgantes en esa misma corrida (inspeccioné el caso a mano: cada `chunk_id` citado corresponde de verdad al componente y a la cifra que dice citar). Es la demostración, con datos propios y no solo con la teoría del enunciado, de que integridad referencial y fidelidad semántica son garantías distintas: mis `rationale` son frases genéricas ("aligns with similar high-complexity components requiring integration") que no citan el contenido de la fuente en sí, así que el juez de RAGAS —que descompone la respuesta en afirmaciones atómicas y las contrasta contra el contexto— no encuentra con qué respaldarlas, aunque la cifra y el `chunk_id` sean perfectamente reales. `answer_relevancy` también sale bajo en las cinco queries (0.27–0.47): sospecho que es un artefacto de formato — RAGAS reconstruye preguntas a partir de mi respuesta para compararlas por embedding contra la query original, y mi respuesta es una lista de líneas técnicas ("component: Xh — rationale"), no una respuesta narrativa que se parafrasee de vuelta a la pregunta amplia. `context_recall` de Q1 (0.40) es el más bajo del set: la recuperación trajo BUD-2024-001 con fuerza pero se quedó corta en representar BUD-2024-002 y BUD-2024-010, que mi propio `ground_truth` sí exige para PSD2 y MFA.
