# claude-modelos-gratis

Usa Claude Code en Windows con modelos de IA gratis (NVIDIA, Gemini, OVH, Z.ai, Ollama Cloud, OpenRouter y otros). Sirve para seguir trabajando cuando se acaban los créditos de Anthropic, y para que los subagentes y las tareas de código no gasten tus créditos.

Hay cuatro piezas:

- **Un router local** en `127.0.0.1:8795`. Claude Code le habla como si fuera la API de Anthropic. El router elige un modelo gratis y, si falla o llega a su límite, pasa solo al siguiente.
- **Mods de Claude Code** (plugins con panel): `/modelos`, `/opencode`, `/freebuff`.
- **Drivers para opencode y freebuff**, dos CLIs de código con planes gratis. Claude les delega tareas acotadas sin abrir ventanas.
- **Skills, agentes y un workflow** (`/free`, `/freegrupo`, `motores-gratis`) que reparten el trabajo entre los modelos gratis y dejan a Claude solo lo que no se resolvió.

## Para quién es

Para quien usa Claude Code en Windows y quiere gastar menos créditos, o seguir trabajando sin ellos. Los modelos gratis son bastante más flojos que Opus o Sonnet programando. Sirven bien para tareas acotadas con un test que lo compruebe. Para decisiones de criterio, sigue usando Claude.

## Requisitos

- Windows 10 u 11.
- Python 3.10 o superior.
- Node.js y npm.
- Claude Code con soporte de mods, cargados desde la variable `CLAUDE_CODE_PLUGIN_DIRS` (el instalador la rellena en `~/.claude/settings.json`).
- Para freebuff: `pip install pywinpty pyte`.
- Tus propias claves gratis de los proveedores que quieras usar (ver `docs/CLAVES.md`).

## Instalación rápida

1. Clona o descarga este repo y abre una terminal en su carpeta.
2. Mira qué haría el instalador, sin cambiar nada:
   ```
   python instalar.py --en-seco
   ```
3. Instala:
   ```
   python instalar.py
   ```
   No pisa nada que ya exista. Con `--forzar` sí lo pisa, y antes guarda una copia `.antes-instalar-<fecha>`.
4. Instala los CLIs y haz el primer inicio de sesión de cada uno a mano (ver `docs/OPENCODE-FREEBUFF.md`):
   ```
   npm i -g @opencode/cli
   npm i -g freebuff
   pip install pywinpty pyte
   ```
5. Pon tus claves en `~/.modelos-libres/claves.json` (ver `docs/CLAVES.md`), reinicia Claude Code y escribe `/modelos`.

Opciones del instalador: `--home`, `--motor`, `--claude` (cambian las carpetas), `--sin-settings` (no toca `settings.json`; te dice qué añadir a mano), `--sin-atajos` (sin `claude-libre` en la carpeta de npm).

Por defecto el motor va a `~/modelos-libres` y todo lo de Claude Code a `~/.claude`.

## Uso rápido

| Quieres | Escribe |
|---|---|
| Seguir sin créditos, con modelos gratis | `claude-libre` (en una terminal) |
| Tu Claude de siempre, con salida a los gratis si se acaban los créditos | `claude-libre --hibrido` |
| Ver qué modelo hace cada nivel | `/modelos` (dentro de Claude Code) |
| Que los subagentes salgan gratis | `/free on` |
| Mandar una tarea de código a opencode o freebuff | `/opencode <tarea>` o `/freebuff <tarea>` |
| Repartir varias tareas entre los dos | `/freegrupo` |
| Ver si el router vive | `claude-libre --estado` |

## Mapa de carpetas

| Carpeta | Qué hay |
|---|---|
| `instalar.py` | el instalador |
| `claves.example.json` | plantilla vacía de claves |
| `motor/` | router, lanzador `claude-libre`, drivers `opencode/oc.py` y `freebuff/fb.py`, listas de modelos, catálogo, pruebas |
| `claude/mods/` | los mods: `modelos`, `opencode` y `freebuff` |
| `claude/skills/` | las skills `free` y `freegrupo` |
| `claude/agents/` | los agentes `opencode` y `freebuff` |
| `claude/workflows/` | el workflow `motores-gratis.js` |
| `docs/` | las guías de abajo |

## Guías

- [`docs/CLAVES.md`](docs/CLAVES.md): cómo conseguir y guardar las claves.
- [`docs/OPENCODE-FREEBUFF.md`](docs/OPENCODE-FREEBUFF.md): instalar y usar opencode y freebuff.
- [`docs/PANEL.md`](docs/PANEL.md): el panel `/modelos`.
- [`docs/COMO-FUNCIONA.md`](docs/COMO-FUNCIONA.md): arquitectura.
- [`docs/PARA-TU-CLAUDE.md`](docs/PARA-TU-CLAUDE.md): instrucciones para que tu propio Claude Code haga la instalación.
- [`motor/README.md`](motor/README.md) y [`motor/docs/COMPATIBILIDAD.md`](motor/docs/COMPATIBILIDAD.md): detalle técnico del motor.

## Privacidad

Los planes gratis pueden guardar lo que envías, usarlo para entrenar modelos o ambas cosas. Nunca mandes claves, contraseñas, archivos `.env`, correos ni datos privados.

Lo que el sistema hace por ti:

- El router quita de las peticiones el bloque de git status y el correo que Claude Code añade, y cualquier cadena `sk-ant-`.
- Puedes añadir tus propios términos a quitar con la variable de entorno `MODELOS_LIBRES_PRIVADO` (ver `docs/PARA-TU-CLAUDE.md`).
- El lanzador quita del entorno las variables con claves o tokens.
- El workflow y `/freegrupo` rechazan encargos que nombren `.env`, claves, credenciales o contraseñas.

Nada de esto sustituye tu criterio: no pases datos privados por modelos gratis.

## Desinstalar

1. `claude-libre --detener` (para el router).
2. En `~/.claude/settings.json`, quita las rutas de los mods de `env.CLAUDE_CODE_PLUGIN_DIRS`. El instalador dejó una copia `settings.json.antes-modelos-gratis-<fecha>`.
3. Borra las carpetas instaladas:
   - `~/modelos-libres` (o la que pasaste con `--motor`)
   - `~/.claude/mods/{modelos,opencode,freebuff}`
   - `~/.claude/skills/free` y `~/.claude/skills/freegrupo`
   - `~/.claude/agents/opencode.md` y `~/.claude/agents/freebuff.md`
   - `~/.claude/workflows/motores-gratis.js`
   - `claude-libre` y `claude-libre.cmd` de la carpeta global de npm (`npm prefix -g`)
4. Si quieres borrar también los datos: `~/.modelos-libres`, `~/.opencode-mod`, `~/.freebuff`, `~/.freegrupo`. Ahí están tus claves y el registro de trabajos.

## Lo que no está incluido

- Tus claves. Las pones tú.
- Tu historial de peticiones ni el estado de ninguna sesión.
- Los tipos de Claude Code que van en `.claude-plugin/types/` de cada mod (son de Anthropic y pesan 1,5 MB por mod). Los tipos propios de cada mod (`types/index.d.ts`) sí están. No hacen falta para que funcione; solo dan autocompletado en el editor si tocas el código de los mods.
- Los programas `opencode` y `freebuff`: se instalan aparte con npm.

## Licencia

MIT.
