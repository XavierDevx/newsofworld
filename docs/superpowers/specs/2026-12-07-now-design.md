# NOW: News of World — Diseño

Fecha: 2026-12-07 · Estado: aprobado el 2026-12-08 · Siguiente paso: plan de implementación (no iniciado)

## 1. Intención

NOW no es solo un lector de noticias: es **un lugar para entender el contexto** de lo que pasa en el mundo. La unidad del producto no es el artículo sino la **historia** (un conjunto de artículos de muchas fuentes sobre el mismo hecho), con su contexto: qué pasó, qué había pasado antes, quién lo dice y desde qué línea editorial.

**Principio central (Javier, 2026-12-08):** una noticia no es solo lo que pasó hoy, sino **cómo llegamos a ella**: es una colección de eventos y hechos anteriores. NOW muestra, para cada historia, un camino acotado de **3 a 5 antecedentes** que explican cómo se llegó al tema. No es un bucle infinito: el camino tiene principio y fin, y basta para entender.

Es un proyecto de portafolio (no un producto) orientado a **ingeniería de datos, uso de APIs y backend**, desarrollado en colaboración con IA. Debe poder revisarse en vivo y leerse en el repositorio.

Por qué existe (palabras de Javier): Google News prioriza fuentes de baja calidad; Feedly tiene buena interfaz pero IA de pago; Inoreader acumula fuentes que no se alcanzan a consumir; el formato AMP no gusta. Se quiere IA gratuita para resumir e interpretar, amplitud global sin sesgo ideológico pero entendiendo la visión editorial de cada fuente, y priorizar información que viene de agencias.

## 2. Objetivos

- G1. Agrupar artículos de múltiples fuentes y idiomas en **historias**.
- G2. Definir "tendencia" de forma medible, resistente a la sindicación (20 medios republicando un cable cuentan como una fuente).
- G3. Priorizar la **noticia primaria** (primera publicación y/o atribuida a agencia) y mostrar después análisis y otras fuentes.
- G4. **Contexto por historia** generado con IA gratuita, con cada afirmación enlazada a un artículo fuente.
- G5. **Grafo del tema** (entidades, eventos, relaciones) para ver antecedentes.
- G6. **Perfil editorial descriptivo por fuente** (país, propiedad/financiamiento, tipo, línea editorial en texto), curado, con procedencia visible.
- G7. Digest diario **finito** ("lo que importa hoy"), no scroll infinito.
- G8. Ranking en dos capas: tendencia calculada + personalización aprendida, explicable ("por qué ves esto") y con métricas visibles.
- G9. Multimedia: videos de YouTube (RSS de canales) y publicaciones de Bluesky/Mastodon relacionadas con la historia.
- G10. Importar OPML (p. ej. de Inoreader) y puntuar esas fuentes junto con las globales.
- G11. Lectura limpia (sin AMP) de la nota completa.
- G12. Clima por geolocalización (widget menor).
- G13. Interfaz fluida y moderna, PWA.
- G14. **Analítica de consumo**: registrar localmente qué lee, descarta y cuánto tiempo (fuente, región, tema, línea editorial) y mostrar "tu dieta informativa"; esa señal alimenta el ranking. Se calcula en la base de datos, sin enviar datos personales a ningún LLM.
- G15. **Proveedor de IA intercambiable** (Gemini o DeepSeek) detrás de una interfaz común. La IA se limita a resumir y a extraer entidades/relaciones para el grafo; no necesita ser un modelo potente.
- G16. **"Cómo llegamos aquí"**: para cada historia, una cadena de 3 a 5 antecedentes (noticias o eventos previos reales y enlazados), ordenados cronológicamente hasta la noticia actual, cada uno con una línea que explica su relación con el siguiente (causa, antecedente, reacción, escalada). Es la función central del producto.

## 3. No objetivos y anti-objetivos

No objetivos: cuentas de usuario, pagos, app nativa, uso comercial, X/Twitter (no tiene lectura gratuita), contenido tras paywall.

Anti-objetivos (se considera fallo aunque "funcione"):
- Un único puntaje izquierda-derecha de las fuentes.
- Ranking que premie clickbait o volumen de republicación.
- Contexto de IA sin fuente enlazada (si no hay sustento, se muestra "sin fuente", no se inventa).
- Scroll infinito.
- Republicar texto completo de terceros de forma pública y persistente.

## 4. Restricciones

- Costo cero o casi cero: Gemini free tier, Open-Meteo (sin key), RSS, GDELT, hosting gratuito.
- Las agencias no ofrecen RSS directo utilizable: Reuters cerró los suyos en 2020 y los de AP dejaron de funcionar en lectores en 2024. Por tanto "agencia primero" se define por datos (ver 6.2), no por feed directo.
- Legal/copyright: el texto completo se extrae **a demanda del lector, de forma transitoria y sin almacenarlo**; lo persistido son metadatos, embeddings, resúmenes con citas y enlaces. Esta restricción pesa sobre el diseño del modo lectura.
- Uso de IA acotado por cuota: toda generación con el LLM (Gemini o DeepSeek) ocurre en el worker (por historia, cacheada por hash de contenido), nunca por visita.

## 5. Enfoques considerados

- **A. Python + FastAPI + Postgres, worker de ingesta separado de la API** (elegido). Cubre backend, APIs y datos con el stack que ya domina; permite capas raw/limpio/enriquecido, idempotencia, CI y tests.
- B. Cloudflare Workers + D1 + Cron (TypeScript): barato y siempre activo, pero parece más app web que ingeniería de datos y el extractor de artículos es más limitado.
- C. Estilo warehouse (DuckDB/Parquet + modelos tipo dbt + API): lo más fuerte en datos, pero el producto queda en segundo plano.

Elegido por Javier: **A**.

## 6. Diseño

### 6.1 Arquitectura

1. **Ingesta** (worker programado): lee el registro de fuentes y OPML; descarga RSS; guarda crudo (capa raw) con ETag/If-Modified-Since, reintentos con backoff y límites de tasa por dominio. Idempotente por URL canónica (se quita AMP y parámetros de tracking).
2. **Normalización**: artículo limpio (título, fecha, fuente, idioma, URL canónica, extracto), detección de sindicación y de atribución a agencia ("según AFP", "(Reuters)", "AP").
3. **Agrupación en historias**: embeddings multilingües + clustering incremental; la historia hereda hora de primera publicación y artículo primario.
4. **Enriquecimiento (LLM intercambiable, en el worker)**: resumen de la historia y contexto con citas a artículos; extracción de entidades y relaciones. Cache por hash del conjunto de artículos. Un adaptador común permite usar Gemini (free tier) o DeepSeek (muy barato) según configuración; solo se envía contenido público de noticias, nunca datos de lectura del usuario. Los embeddings se calculan con un modelo multilingüe local en el worker (no dependen del proveedor de LLM).
5. **Grafo**: entidades, eventos y relaciones en Postgres (tablas de nodos y aristas); GDELT como enriquecimiento opcional/relleno histórico, no como dependencia.
6. **Ranking**: capa 1 tendencia = f(fuentes independientes, velocidad, recencia, calidad de fuente); capa 2 personalización = modelo simple (regresión logística o bandit) entrenado con clics, descartes y tiempo de lectura; evaluación offline y panel de métricas.
7. **API** (FastAPI): historias, digest, grafo, fuentes, clima, importación OPML.
8. **Front**: React + TypeScript (Vite), PWA.

### 6.2 Reglas de datos clave

- Una historia cuenta fuentes **independientes**: artículos que republican el mismo cable se colapsan.
- "Noticia primaria": el artículo más temprano del clúster, con preferencia por atribución a agencia o por fuentes de agencia/medios públicos.
- Registro de fuentes (YAML versionado, 60–100 al inicio): país, idioma, tipo (agencia, estatal, público, privado, partidista, tabloide), propiedad/financiamiento, línea editorial en texto, calidad, procedencia de cada etiqueta. Gemini puede ayudar a redactar; Javier revisa. No se usan ratings de terceros por dependencia de licencias.
- Multimedia: RSS de canales de YouTube y feeds de Bluesky/Mastodon, asociados a la historia por entidades y similitud.

### 6.2a Cómo se construye "Cómo llegamos aquí" (propuesta del diseñador)

1. **Candidatos (sin IA):** para la historia actual, buscar artículos y eventos anteriores por entidades compartidas, cercanía temporal y similitud de embeddings, en la base propia y en archivos externos.
2. **Selección (IA acotada):** el LLM recibe solo los candidatos recuperados y elige 3–5 que forman la cadena, con una línea por enlace y un tipo de relación. **No puede añadir nada que no esté entre los candidatos**; cada nodo apunta a un artículo o evento real.
3. **Tope y final:** máximo 5 nodos; la interfaz muestra "fin del camino". Profundizar es una acción explícita del lector, no un scroll automático.
4. **Honestidad:** las relaciones causales son inferidas por IA; se muestran etiquetadas como tales, con los artículos fuente a la vista. Si no hay antecedentes con sustento suficiente, se muestran menos nodos o ninguno.
5. **Arranque en frío:** al iniciar, la base propia no tiene historia. Los antecedentes de semanas o meses atrás dependen de archivos externos (Guardian y NYT para archivo, GDELT, y a evaluar un portal de eventos tipo Wikipedia) y de un relleno inicial; las APIs gratuitas de noticias solo alcanzan entre 48 horas y un mes de historia.
6. **Evaluación:** conjunto pequeño de historias etiquetadas a mano (¿la cadena propuesta es razonable?) y métricas de cobertura (porcentaje de historias con cadena sustentada).

### 6.2b APIs de noticias a integrar (revisión del 2026-12-07)

Principio: **RSS es la columna vertebral de la frescura**; las APIs gratuitas de noticias aportan archivo, texto completo y señal global, no tiempo real.

- Integrar: **Guardian Open Platform** (500 llamadas/día, archivo completo y texto, clave gratuita; uso no comercial) y **NYT** (500/día) para contexto histórico y fuentes primarias de análisis; **GDELT** (sin clave) para señal global multilingüe y apoyo al grafo.
- Opcionales: NewsData.io (200 créditos/día, 12 h de retraso, 48 h de historia) y GNews (100 solicitudes/día, 12 h de retraso, solo no comercial): sirven para descubrir cobertura, no para "ahora".
- Descartadas: NewsAPI.org (el plan gratuito prohíbe staging y producción, incluso interno).
- Limitación general: la mayoría de estas APIs devuelve solo titular y fragmento; el texto completo se obtiene a demanda desde la URL.
- Cada integración queda detrás de un conector con la misma interfaz, con cuota y retraso declarados en configuración.

### 6.3 Pantallas (borrador)

- **Hoy**: digest finito con las historias del día y un final claro.
- **Historia**: noticia primaria arriba; luego análisis y otras fuentes con su perfil editorial; línea de tiempo y grafo de contexto; videos y publicaciones relacionadas.
- **Fuentes**: registro con perfiles y procedencia; importar OPML.
- **Modo lectura**: texto limpio a demanda, sin AMP.
- Widget de clima por geolocalización (Open-Meteo).

## 7. Fases

1. Núcleo: ingesta, normalización, historias, tendencia, resumen con citas, digest, API y front básico, despliegue, README con arquitectura.
2. Grafo de contexto y línea de tiempo.
3. Multimedia (YouTube, Bluesky/Mastodon).
4. Personalización con ML y panel de métricas.

## 8. Calls del diseñador (por validar)

- Hosting: Fly.io o Render + Postgres en Neon.
- Front en React + Vite + TypeScript; PWA.
- Clima con Open-Meteo (sin key).
- Las keys de IA (Gemini o DeepSeek) viven solo en el backend; opcionalmente el usuario puede poner la suya en el navegador para preguntas bajo demanda.
- Embeddings con un modelo multilingüe local; el LLM solo resume y extrae entidades.
- Analítica de consumo local y panel "tu dieta informativa" (idea mía, no pedida textualmente).
- El nombre en la interfaz: "NOW" con subtítulo "News of World".
- Personalización inicial con un perfil anónimo local; se documenta como limitación que con pocos usuarios el modelo es una demostración.

## 8b. Repositorio público, licencia, auditoría y política de fuentes (2026-12-08)

**Propósito del repo:** portafolio público, no producto. Otras personas pueden leerlo, aprender y proponer mejoras; Javier lo mantiene con el tiempo. Debe estar protegido contra uso para monetizar su trabajo.

- **Licencia (confirmada por Javier el 2026-12-08):** código bajo PolyForm Noncommercial 1.0.0 (source-available, no aprobada por la OSI; permite cualquier uso no comercial, incluido personal, educativo y de organizaciones sin fines de lucro). Documentación y registro de fuentes bajo CC BY-NC-SA 4.0. README que diga "source-available", no "open source". Aportes con DCO para poder hacer valer la licencia. Alternativa más laxa: PolyForm Shield (solo prohíbe productos competidores). No es asesoría legal.
- **El repo no contiene texto de artículos de terceros**; solo metadatos, resúmenes con cita y enlaces.
- **Auditoría automatizada (puertas en CI):** Lighthouse (rendimiento, accesibilidad, SEO), axe-core o pa11y (accesibilidad), Playwright (pruebas de extremo a extremo y capturas), escaneo de secretos (gitleaks) antes de publicar y en cada commit, auditoría de dependencias y de licencias compatibles con la elegida, linting y tipos. Una revisión de código asistida por IA como complemento, no como sustituto.
- **Diseño no genérico:** se usa la skill de diseño frontend ya disponible más una guía "anti-genérico" a elegir; dirección de arte definida antes de escribir componentes (tipografía, color, densidad de lectura, movimiento).
- **Política de acceso por fuente** en el registro (`access_policy`): `link_only` (solo enlace al sitio), `reader_transient` (modo lector a demanda, sin almacenar) o `reader_licensed` (fuentes con licencia abierta que permite republicar). Se respetan robots.txt y términos de cada sitio, y el README publica un contacto para retirar una fuente. Prioridad de fuentes: agencias y medios públicos, medios alternativos e independientes, blogs y publicaciones especializadas; las licencias abiertas se verifican una por una antes de habilitar `reader_licensed`.

## 8c. Estrategia de desarrollo

Decidida con la skill `elegir-estrategia-desarrollo` (ver `.claude/skills/elegir-estrategia-desarrollo/references/casos.md`): híbrido. SDD ligero y spec-anchored para contratos, datos y política legal; EDD (verificación primero) para las partes probabilísticas, con un set de evaluación etiquetado a mano como precondición de "Cómo llegamos aquí"; ODD orgánico como modo de trabajo diario con criterio escrito de "tarea grande" y un paso de riesgo hecho por alguien distinto del autor del cambio; interfaz exploratoria guiada por `DESIGN.md`. Primeros artefactos antes de código de producto: contratos mínimos, set de evaluación y `DESIGN.md`.

## 9. Pendiente para el constructor

Elección de modelo de embeddings multilingüe, algoritmo exacto de clustering incremental, esquema detallado de tablas, estructura del repo, y lista inicial de fuentes.
