# Esquema del registro de fuentes

Archivo: `sources/sources.yaml`, lista `sources`. Validado en CI por `now.registry.SourceEntry`.

| Campo | Valores | Notas |
|---|---|---|
| `id` | slug `[a-z0-9-]` único | |
| `name`, `country`, `language` | texto; país ISO o `INT`; idioma ISO | |
| `type` | agency, state, public, private, partisan, tabloid, independent, specialized | |
| `ownership` | texto | quién la posee o financia |
| `editorial_line` | texto descriptivo | sin puntaje izquierda-derecha |
| `quality` | high, medium, low | |
| `provenance` | texto obligatorio | de dónde sale cada etiqueta |
| `access_policy` | link_only, reader_transient, reader_licensed | |
| `feed_url` | URL del RSS o Atom | |
| `license_url` | URL | obligatoria si `access_policy` es `reader_licensed` |

Reglas: se parte en `link_only`; subir a `reader_transient` solo tras revisar robots.txt y términos del sitio; `reader_licensed` solo con licencia abierta verificada una por una.
