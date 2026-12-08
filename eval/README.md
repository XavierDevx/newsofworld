# Set de evaluación de agrupación

1. Corre ingesta contra feeds reales y luego `python backend/scripts/export_candidates.py 100`.
2. Abre `eval/candidates.csv` y llena `story_label` (mismo número = misma historia; deja vacío lo que no sirva). Se necesitan al menos 60 artículos etiquetados.
3. Guarda el resultado como `eval/clustering_labeled.csv`.
4. Corre `pytest -m eval` (usa el modelo multilingüe real; requiere acceso a Hugging Face).

Los titulares y extractos de terceros en estos CSV son datos de evaluación: **no los publiques en el repo** (el CSV etiquetado está en `.gitignore`).
