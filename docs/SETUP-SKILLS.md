# Skills de diseño: instalación y revisión

Objetivo: una interfaz limpia y no genérica. Se instalan **desde Claude Code**, después de revisarlas. Información verificada el 2026-12-08 en el README de cada repositorio.

## 0. Antes de instalar cualquier skill de terceros

Una skill es texto que Claude seguirá, y algunas traen scripts que se ejecutan en tu máquina. La cantidad de estrellas no es garantía.

- Lee el manifiesto del plugin (`.claude-plugin/`) y los `SKILL.md`.
- Lee los scripts que se ejecutan (`scripts/`, `install.sh`).
- Revisa la licencia (ambas son MIT).
- Prefiere la instalación como plugin: se actualiza y se desinstala con el gestor de plugins.
- Después de instalar o actualizar, **inicia una sesión nueva**: las skills se cargan al comenzar.

## 1. taste-skill (dirección de arte y revisión en navegador)

Repositorio: https://github.com/Leonxlnx/taste-skill · Licencia MIT.

Dentro de Claude Code:

```
/plugin marketplace add Leonxlnx/taste-skill
/plugin install taste-skill@taste-skill
```

- Actualizar: `/plugin update`.
- Queda con el prefijo `taste-skill:`, por lo que no choca con otras skills.
- Requisitos: **Node 22 o superior** y Chrome, Edge o Chromium (si el navegador está en otra ruta, define `CHROME_PATH`). ffmpeg es opcional.
- No requiere API keys. Las fotos, íconos y fuentes extra necesitan red.
- Alternativa no específica de Claude: `npx skills add https://github.com/Leonxlnx/taste-skill --skill "design-taste-frontend"`.
- Desde un clon: `./install.sh` crea un enlace simbólico a Claude Code (y se actualiza con `git pull`).

## 2. anti-slop (filtro contra UI y texto genéricos)

Repositorio: https://github.com/miqdadbadjuber/anti-slop · Licencia MIT.

Dentro de Claude Code:

```
/plugin marketplace add https://github.com/miqdadbadjuber/anti-slop
/plugin install antislop@anti-slop
```

- Alternativa recomendada por su README: `npx antislop-ai` (pregunta qué skills instalar y dónde).
- **Ojo:** `npx antislop` (sin `-ai`) es **otro paquete**, no este proyecto.
- Trae seis skills: `antislop` (núcleo, siempre cargada), `antislop-ui`, `antislop-copywriting`, `antislop-human`, `antislop-layoutmobile` y `antislop-code`.
- Es un **filtro, no una guía de estilo**: para una interfaz que se va a publicar, necesita un `DESIGN.md` con la dirección. Por eso en este proyecto el `DESIGN.md` va antes de escribir componentes.
- No se actualiza sola; los plugins se actualizan con su gestor.

## 3. Ya disponible

- `frontend-design`: guía para decisiones visuales intencionales, no plantillas por defecto. Si no la tienes en Claude Code, instala el plugin correspondiente.

## 4. Opcional, para evaluar después

- `plugin87/ux-ui-agent-skills` (https://github.com/plugin87/ux-ui-agent-skills, MIT): tokens de diseño y puertas de accesibilidad WCAG que hacen fallar el build. Sirve para la auditoría más que para el estilo.

## 5. Auditoría del sitio (herramientas estándar para el CI)

No son skills; son herramientas que se corren en el pipeline:

- Lighthouse: rendimiento, accesibilidad, SEO.
- axe-core o pa11y: accesibilidad.
- Playwright: pruebas de extremo a extremo y capturas.
- gitleaks: secretos, antes de publicar y en cada commit.
- Auditoría de dependencias y de licencias compatibles con PolyForm Noncommercial.
- Una revisión de código asistida por IA como complemento, no como sustituto.
