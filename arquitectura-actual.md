# Diagnóstico arquitectónico del sistema RAG actual

> Ejercicio pre-Sesión 09. Estado del repo: cierre de Sesión 08 (`pre-session-08`,
> commit `1ff225f`). Todo el código vive en `estimador-cag/`.

## 1. Diagrama de la arquitectura actual

**Nota honesta antes del diagrama**: el enunciado asume una arquitectura de tres
capas (frontend / backend de negocio en Rails / servicio IA) construida en sesiones
anteriores del programa. Este repo **no tiene esa separación**: es un monolito
Python con dos piezas — una interfaz Streamlit y un servicio FastAPI — que viven en
el mismo proceso/repositorio, sin un backend de negocio independiente. El diagrama
de abajo refleja eso tal cual, en vez de forzar tres cajas que no existen.

```mermaid
flowchart TB
    subgraph frontend["Frontend"]
        ST["Streamlit UI<br/>streamlit_app.py"]
    end

    subgraph business["Backend de negocio"]
        NONE["No existe como servicio separado.<br/>Streamlit importa funciones Python<br/>directamente (in-process), no hay HTTP<br/>de por medio ni una capa Rails."]
    end

    subgraph ia["Servicio IA — FastAPI (app/)"]
        direction TB
        subgraph cag["CAG estático + memoria conversacional (S01-S06)"]
            EST["routers/estimations.py<br/>POST /api/v1/estimate"]
            SESS["routers/sessions.py<br/>POST /api/v1/sessions<br/>POST /api/v1/sessions/{id}/estimate"]
            LLM["services/llm_service.py<br/>services/llm_wrapper.py<br/>prompts/loader.py"]
        end
        subgraph ep["embedding_pipeline/ (S07-S08)"]
            CHUNK["chunker.py<br/>JSONStructuralChunker"]
            EMB["embedder.py<br/>OpenAIEmbedder (embed_one/embed_many)"]
            ING["router.py<br/>POST /api/v1/embeddings/ingest"]
            SEARCH["search_router.py<br/>POST /api/v1/search"]
            MODELS["models.py<br/>Document, Chunk (SQLAlchemy)"]
        end
        DB[("PostgreSQL + pgvector<br/>documents, chunks<br/>sin índice vectorial")]
    end

    ST -->|"import directo (sin HTTP)"| SESS
    ST -->|"import directo (sin HTTP)"| EST
    EST --> LLM
    SESS --> LLM
    ING --> CHUNK
    ING --> EMB
    CHUNK -.->|"comparten schemas.Budget/Chunk, sin llamada real entre módulos"| EMB
    ING --> MODELS
    MODELS --> DB
    SEARCH --> EMB
    SEARCH --> DB

    CAGEND["FIN DEL FLUJO CAG:<br/>estimación generada solo desde<br/>el prompt Jinja2 + historial,<br/>nunca consulta la BD vectorial"]
    SEARCHEND["FIN DEL FLUJO RAG:<br/>/search devuelve chunks + distancia,<br/>nadie los consume después"]

    LLM -.-> CAGEND
    SEARCH -.-> SEARCHEND

    style CAGEND fill:#4a1010,stroke:#c0392b,color:#fff
    style SEARCHEND fill:#4a1010,stroke:#c0392b,color:#fff
    style NONE fill:#333,stroke:#888,color:#ccc,stroke-dasharray: 5 5
```

Lo que hay hoy, en una frase: **dos sistemas que no se hablan**. El flujo CAG
(`estimations.py` / `sessions.py`) genera estimaciones a partir de un prompt
estático + memoria de sesión, sin tocar nunca la base vectorial. El flujo de
embeddings (`embedding_pipeline/`) sabe chunkear, vectorizar, persistir y buscar
por similitud, pero nada en el repo llama a `/search` desde el flujo de
estimación. Son dos features del mismo servicio que conviven sin integrarse.

## 2. Trace anotado de `02_ambiguous.txt`

Transcripción usada: [`estimador-cag/examples/transcripts/02_ambiguous.txt`](estimador-cag/examples/transcripts/02_ambiguous.txt)
(sintética, escrita para este ejercicio — cliente que divaga, mezcla un aparte
de retail con el proyecto real de salud, y solo dos frases dan pistas concretas:
"algo tipo Stripe Connect pero para el sector salud" y "la conciliación contable
con SAP no es negociable").

Estado de la base al momento del trace: 15 `documents` / 62 `chunks` (el corpus
sintético de la Sesión 07/08), sin índice vectorial.

### Paso 1 — Embeber la transcripción completa

Comando ejecutado (módulo de embeddings directamente, no hay endpoint HTTP de
"solo embeber" en el servicio — ver Fallo 3):

```bash
cd estimador-cag
uv run python -c "
from app.embedding_pipeline.embedder import embed_one
transcript = open('examples/transcripts/02_ambiguous.txt', encoding='utf-8').read()
print('chars:', len(transcript))
vec = embed_one(transcript)
print('dimension:', len(vec))
print('first_3:', vec[:3])
print('last_3:', vec[-3:])
norm = sum(x*x for x in vec) ** 0.5
print('norm:', norm)
"
```

Respuesta cruda:

```
chars: 1402
dimension: 1536
first_3: [-0.006404876708984375, 0.028656005859375, 0.0026264190673828125]
last_3: [-0.00720977783203125, 0.007595062255859375, 0.0201568603515625]
norm: 1.0004480466634222
```

**Comentario**: 1536 dimensiones, norma ≈ 1.0 (embeddings de OpenAI vienen
normalizados, como se documentó en la Sesión 08). Ese vector es un único punto que
tiene que representar *a la vez* "marketplace de pagos con KYC para clínicas en
Alemania", "conciliación con SAP", el aparte irrelevante sobre la tienda de ropa
del socio, y el comentario sobre el curso de gestión de proyectos. No hay forma de
inspeccionar a simple vista qué codificó — eso es justamente el problema: es un
promedio ciego de señal técnica y ruido conversacional, sin ninguna etapa
intermedia que separe lo uno de lo otro antes de embeber.

### Paso 2 — Búsqueda semántica con la transcripción completa

El endpoint `/search` de la Sesión 08 recibe texto crudo (`query: str`) y lo
embebe internamente — no un vector — así que el trace usa la transcripción tal
cual, tal como quedó implementado en S08:

```bash
curl -s -X POST http://localhost:8099/api/v1/search \
  -H "Content-Type: application/json" \
  -d "$(python3 -c "
import json
t = open('estimador-cag/examples/transcripts/02_ambiguous.txt', encoding='utf-8').read()
print(json.dumps({'query': t, 'k': 5}))
")"
```

Respuesta cruda (recortada a los campos relevantes de cada resultado):

```json
{
  "search_time_ms": 2334.24,
  "results": [
    {
      "chunk_id": 28, "document_id": 7, "distance": 0.6324,
      "content": "[Project: Patient record management system for a multi-clinic provider] [sector: healthcare | 2023] Component: Appointment scheduling service...",
      "metadata": {"budget_id": "BUD-2023-005", "client_sector": "healthcare", "complexity": "medium", "estimated_hours": 110}
    },
    {
      "chunk_id": 31, "document_id": 8, "distance": 0.6394,
      "content": "[Project: Telemedicine platform for remote consultations and e-prescriptions] [sector: healthcare | 2024] Component: Video consultation service...",
      "metadata": {"budget_id": "BUD-2024-006", "client_sector": "healthcare", "complexity": "high", "estimated_hours": 150}
    },
    {
      "chunk_id": 16, "document_id": 4, "distance": 0.6442,
      "content": "[Project: Online marketplace revamp with improved search and checkout] [sector: ecommerce | 2023] Component: Checkout with Stripe integration...",
      "metadata": {"budget_id": "BUD-2023-003", "client_sector": "ecommerce", "complexity": "high", "estimated_hours": 110}
    },
    {
      "chunk_id": 29, "document_id": 7, "distance": 0.6593,
      "content": "[Project: Patient record management system for a multi-clinic provider] [sector: healthcare | 2023] Component: HL7 integration service...",
      "metadata": {"budget_id": "BUD-2023-005", "client_sector": "healthcare", "complexity": "high", "estimated_hours": 130}
    },
    {
      "chunk_id": 27, "document_id": 7, "distance": 0.6705,
      "content": "[Project: Patient record management system for a multi-clinic provider] [sector: healthcare | 2023] Component: HIPAA-compliant patient record database...",
      "metadata": {"budget_id": "BUD-2023-005", "client_sector": "healthcare", "complexity": "high", "estimated_hours": 160}
    }
  ]
}
```

(JSON completo, sin recortar, en [`estimador-cag/examples/transcripts/02_ambiguous_search_response.json`](estimador-cag/examples/transcripts/02_ambiguous_search_response.json).)

### Paso 3 — Comentario por chunk

- **`chunk_id=28`, `BUD-2023-005` (MediTrack, healthcare, scheduling)** — sector
  correcto (salud), pero es "programación de citas", no tiene nada que ver con lo
  que el cliente pidió (marketplace de pagos entre clínicas y proveedores). Parcialmente
  relevante solo por el sector, no por el contenido.
- **`chunk_id=31`, `BUD-2024-006` (CarePlus, healthcare, videoconsulta)** — mismo
  patrón: sector correcto, contenido irrelevante (telemedicina por vídeo, no pagos
  ni marketplace).
- **`chunk_id=16`, `BUD-2023-003` (ShopWave, **ecommerce**, checkout Stripe)** —
  este es el resultado que más preocupa: sector equivocado (ecommerce, no salud),
  y probablemente entró al top-5 solo porque el cliente mencionó "Stripe Connect".
  El retriever confundió una mención de marca con relevancia semántica real.
- **`chunk_id=29`, `BUD-2023-005` (MediTrack, HL7)** — sector correcto, contenido
  irrelevante (integración de mensajería HL7 con sistemas de laboratorio).
- **`chunk_id=27`, `BUD-2023-005` (MediTrack, historia clínica)** — mismo patrón:
  sector correcto, contenido irrelevante (base de datos de historiales médicos).

**Honestidad**: ninguno de los cinco resultados es realmente bueno. El corpus
sintético no tiene ningún presupuesto histórico de "marketplace de pagos B2B2C
para sector salud con KYC" — el gap más cercano real es que no existe ese
proyecto en los 15 presupuestos de ejemplo. Dado eso, lo esperable es que el
retriever devuelva "lo menos malo", y es exactamente lo que hace: agarra sector
salud como ancla débil y cuela un resultado de ecommerce por una coincidencia
léxica superficial. El sistema no tiene forma de decir "no tengo nada bueno para
esto" — devuelve 5 resultados con la misma confianza aparente que tendría para
una query con match perfecto (compárese con las distancias de 0.33-0.45 en
[`output_examples.txt`](estimador-cag/output_examples.txt) de la Sesión 08 para
queries que sí tienen match directo en el corpus).

## 3. Diagnóstico: cinco fallos identificados

### Fallo 1 — La señal técnica se diluye al embeber la transcripción cruda

- **Problema observado**: las cinco distancias del trace están comprimidas entre
  0.6324 y 0.6705 (rango de 0.04), muy por encima de las distancias 0.33-0.45 que
  el mismo sistema produce para queries limpias y cortas (`output_examples.txt`,
  Sesión 08). Ninguno de los cinco resultados recoge las dos señales técnicas
  concretas que el cliente sí dio explícitamente ("Stripe Connect para salud",
  "conciliación con SAP").
- **Causa probable**: se embebe la transcripción de 1402 caracteres completa,
  con ruido conversacional real (la anécdota del socio y su tienda de ropa, el
  curso de gestión de proyectos, la anáfora "lo que hablábamos el otro día") en
  el mismo vector que la señal técnica. El vector resultante es, como predice el
  material de la Sesión 09, un promedio difuso que no apunta con fuerza a ninguna
  región específica del espacio.
- **Propuesta de solución**: una etapa de reformulación de la query previa a la
  búsqueda, que extraiga de la transcripción los campos técnicos relevantes
  (función, tecnologías, sector, restricciones) y descarte el resto antes de
  embeber.

### Fallo 2 — No hay filtrado estructural por sector/metadata, solo similitud pura

- **Problema observado**: `chunk_id=16` (checkout de Stripe, sector **ecommerce**)
  aparece en el top-5 pese a que el cliente pidió explícitamente sector salud en
  Alemania. Coló por una coincidencia léxica ("Stripe Connect") sin relación real
  con el proyecto pedido.
- **Causa probable**: el endpoint `/search` (`app/embedding_pipeline/search_router.py`)
  solo tiene `ORDER BY embedding <=> :query LIMIT :k`, sin ningún `WHERE` sobre
  `chunks.metadata` o `documents.document_type`, aunque la tabla ya tiene el
  índice GIN sobre `metadata` desde la migración `0001_initial_schema.py` sin
  usar.
- **Propuesta de solución**: exponer filtros opcionales de metadata (sector,
  chunk_type) en `SearchRequest` y aplicarlos como `WHERE` adicional, aprovechando
  el índice GIN que ya existe.

### Fallo 3 — No existe ninguna pieza que conecte retrieval con generación

- **Problema observado**: el trace del paso 2 termina en una respuesta JSON con
  chunks y distancias. No hay ningún código en el repo que tome esa respuesta y
  la use para construir un prompt o generar una estimación — se verificó con
  `grep -rn "search" app/routers/ app/services/` y no aparece ninguna referencia
  cruzada entre `embedding_pipeline/` y el flujo de `estimations.py`/`sessions.py`.
- **Causa probable**: `embedding_pipeline/` se construyó (Sesiones 07-08) como
  una feature aislada — chunking, embeddings, persistencia y búsqueda — sin que
  ninguna sesión previa pidiera todavía integrarlo con la generación. Es un gap
  esperado a este punto del programa, no un bug.
- **Propuesta de solución**: un módulo nuevo que ensamble el contexto recuperado
  en un prompt con grounding explícito y llame al LLM, sustituyendo (o
  complementando) el flujo CAG actual para las estimaciones basadas en
  transcripción.

### Fallo 4 — La latencia no distingue el coste de embeber de el coste de buscar

- **Problema observado**: `search_time_ms: 2334.24` en el trace, muy por encima
  de los `search_time_ms` de 350-600 ms vistos en `output_examples.txt` para
  queries cortas — la diferencia es consistente con embeber ~1400 caracteres
  en vez de una query corta, pero el campo `search_time_ms` no lo desglosa: mezcla
  la llamada a la API de embeddings de OpenAI (red, minutos variable) con la
  query SQL a Postgres (que la Sesión 08 midió en ~1.7 ms con `EXPLAIN ANALYZE`
  sobre este mismo corpus).
- **Causa probable**: `search_router.py` mide con un único `time.perf_counter()`
  alrededor de todo el handler (embed + query), sin instrumentar cada etapa por
  separado.
- **Propuesta de solución**: logging/métricas por etapa (embed vs. query SQL),
  aunque sea mínimo, para poder diagnosticar cuellos de botella cuando el corpus
  y el tráfico crezcan y la diferencia deje de ser cosmética.

### Fallo 5 — No hay umbral de relevancia ni señal de "no tengo evidencia suficiente"

- **Problema observado**: pese a que los cinco resultados del trace son, en el
  mejor de los casos, tangencialmente relevantes (ver Paso 3) y en el peor
  directamente de otro sector, el endpoint los devuelve con `k=5` fijo y sin
  ninguna bandera que indique baja confianza. La respuesta tiene exactamente la
  misma forma que tendría para un match perfecto.
- **Causa probable**: `SearchRequest`/`SearchResponse` (Sesión 08) no incluyen
  ningún concepto de `distance_threshold` ni `low_confidence`; el endpoint
  siempre devuelve top-k por diseño, sin importar qué tan malos sean los
  resultados.
- **Propuesta de solución**: un umbral de distancia calibrado empíricamente sobre
  el propio corpus (como describe el material de la Sesión 09) y un campo
  explícito en la respuesta que distinga "encontré evidencia" de "esto es lo
  menos malo que tengo".

## 4. Propuesta de evolución arquitectónica

```mermaid
flowchart TB
    subgraph frontend["Frontend"]
        ST["Streamlit UI<br/>streamlit_app.py"]
    end

    subgraph business["Backend de negocio"]
        NONE["Sigue sin existir como servicio<br/>separado en este repo."]
    end

    subgraph ia["Servicio IA — FastAPI (app/)"]
        direction TB
        subgraph cag["CAG estático + memoria (sin cambios)"]
            EST["routers/estimations.py"]
            SESS["routers/sessions.py"]
            LLM["services/llm_service.py"]
        end
        subgraph ep["embedding_pipeline/ (sin cambios en lo existente)"]
            CHUNK["chunker.py"]
            EMB["embedder.py"]
            ING["router.py — ingest"]
            SEARCHOLD["search_router.py — /search"]
        end
        DB[("PostgreSQL + pgvector")]

        subgraph new["NUEVO — retrieval/ y generation/"]
            REFORM["retrieval/query_reformulator.py<br/>(NUEVO)<br/>transcripción → objeto estructurado<br/>(function, sector, tecnologías, restricciones)"]
            RETRIEVER["retrieval/retriever.py<br/>(NUEVO)<br/>envuelve /search + filtros de metadata<br/>+ distance_threshold"]
            ASSEMBLER["generation/context_assembler.py<br/>(NUEVO)<br/>chunks → bloque de contexto delimitado"]
            GENERATOR["generation/estimator.py<br/>(NUEVO)<br/>prompt con grounding + LLM<br/>→ estimación estructurada + citas"]
        end
    end

    ST -->|"import directo"| SESS
    ST -->|"import directo"| EST
    EST --> LLM
    SESS --> LLM
    ING --> CHUNK
    ING --> EMB
    ING --> DB
    SEARCHOLD --> EMB
    SEARCHOLD --> DB

    REFORM -->|"objeto estructurado"| RETRIEVER
    RETRIEVER -->|"reusa"| SEARCHOLD
    RETRIEVER -->|"chunks + distancias filtrados"| ASSEMBLER
    ASSEMBLER -->|"bloque de contexto"| GENERATOR
    GENERATOR -->|"estimación + fuentes citadas"| NEWEND["Endpoint nuevo:<br/>POST /api/v1/estimate/from-transcript"]

    style REFORM fill:#123d1f,stroke:#2ecc71,color:#fff
    style RETRIEVER fill:#123d1f,stroke:#2ecc71,color:#fff
    style ASSEMBLER fill:#123d1f,stroke:#2ecc71,color:#fff
    style GENERATOR fill:#123d1f,stroke:#2ecc71,color:#fff
    style NEWEND fill:#123d1f,stroke:#2ecc71,color:#fff
    style NONE fill:#333,stroke:#888,color:#ccc,stroke-dasharray: 5 5
```

Las cuatro cajas nuevas (verdes) responden a los fallos de la sección 3.
`query_reformulator` (Fallo 1) convierte la transcripción cruda en un objeto
estructurado (sector, tecnologías, restricciones), no texto libre. `retriever`
(Fallos 2 y 5) envuelve el `/search` ya existente añadiendo filtros de metadata
y un umbral de distancia. `context_assembler` + `estimator` (Fallo 3) son la
pieza que hoy no existe: ensamblan los chunks filtrados en un prompt con
grounding y llaman al LLM. El dato que fluye es: transcripción → objeto
estructurado → chunks filtrados con distancia → bloque de contexto delimitado →
estimación citada. La pieza más crítica, si solo pudiera construir una, es
`query_reformulator`: el trace de la sección 2 muestra que con transcripción
cruda hasta el sector correcto casi se pierde entre ruido y una mención de marca
basta para colar un resultado de otro sector. Ningún ajuste de retrieval o de
prompt compensa una query de entrada que ya llega diluida.
