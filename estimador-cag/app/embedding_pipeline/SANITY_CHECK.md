# Sanity check — `text-embedding-3-small`

Resultados reales de `scripts/compare.py` (modelo `text-embedding-3-small`, sin persistencia, solo sanity check del pipeline).

| Pareja | Similitud coseno |
|---|---|
| A — textos semánticamente cercanos | **0.5957** |
| B — textos no relacionados | **0.1920** |
| C — textos genéricos y ambiguos | **0.5407** |

## Comentario

La Pareja A (autenticación OAuth/JWT en fintech vs. autorización JWT en banca) queda claramente por encima de la Pareja B, que es justo el comportamiento esperado: el modelo separa bien conceptos cercanos de conceptos no relacionados. Lo que sí llama la atención es que la Pareja A (0.5957) queda ligeramente por debajo del umbral orientativo de >0.6 sugerido en el enunciado, y muy cerca de la Pareja C (0.5407), que son dos frases genéricas de dos-tres palabras sin relación de dominio explícita entre sí más allá de "backend"/"API". Esto encaja con la advertencia del material asíncrono sobre la "maldición de la dimensionalidad": en 1536 dimensiones el "cero" de no-relación casi nunca aparece, así que valores entre 0.4 y 0.6 no deben leerse como "moderadamente similar" en términos absolutos, sino calibrarse contra los propios extremos del dataset (aquí, 0.19 como referencia de "no relacionado"). La Pareja B confirma el extremo bajo esperado con margen amplio.
