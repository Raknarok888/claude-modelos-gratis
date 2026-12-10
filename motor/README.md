> **Nota:** este es el README original del motor, escrito durante su desarrollo (oct-2026). Algunos proveedores que cita (Ollama Cloud, casi todo OpenRouter) se retiraron después. El estado vivo está en `catalogo.json` y en el panel `/modelos`. La guía de instalación es el [README principal](../README.md).

# Modelos libres para Claude Code

Para seguir trabajando en Claude Code cuando se te acaban los créditos de Anthropic, con modelos gratis que no son de Anthropic. Hecho el 18-10-2026.

## Empezar

| Qué quieres | Comando |
|---|---|
| Seguir sin créditos, con modelos gratis | `claude-libre` |
| Tu Claude de siempre, con salida automática a los gratis si se acaban los créditos | `claude-libre --hibrido` |
| Ver el panel de modelos dentro de Claude Code | `/modelos` |
| Ver el panel en el navegador | `claude-libre --panel` (o http://127.0.0.1:8795/_libre/) |
| Ver si el router está vivo y qué modo tiene | `claude-libre --estado` |
| Pararlo | `claude-libre --detener` |

`claude-libre` arranca solo el router (un programa pequeño en tu PC) y abre Claude Code ligero: sin MCP, sin skills, sin tu memoria y sin tus ajustes, unos 11.000 a 13.000 tokens por petición (medido el 18-10: 12.132). Los comandos con barra sí funcionan dentro: `/modelos`, `/compact`, `/cerebro`. El Claude Code normal manda unos 177.000 en esta máquina y un modelo gratis no los admite. Todo lo que escribas detrás (`-p "texto"`, `--resume`, `--model sonnet`) se lo pasa a `claude`.

Una sesión de `claude-libre` va **siempre** en modo libre y no cambia nada de las demás. El «modo general» del router (libre o Anthropic) solo afecta a las sesiones `--hibrido`.

Una tarea de varias líneas llega entera desde PowerShell (usa el atajo `claude-libre.ps1`). Desde `cmd.exe` se cortaría en la primera línea: ahí, mejor por la entrada, `type tarea.txt | claude-libre -p`.

## Cómo se reparte según la dificultad

Claude Code ya pide `opus`, `sonnet` o `haiku` según la tarea (lo decide tu mod `cerebro`, y los agentes lo piden con `model`). En `claude-libre` el hilo principal arranca en `opus`, y cerebro lo baja a `sonnet` o `haiku` cuando la tarea es sencilla. El router convierte esos nombres en tres niveles de modelos gratis:

| Claude Code pide | Nivel | Qué es |
|---|---|---|
| `opus`, `fable` | Difícil | los más fuertes que tienes gratis |
| `sonnet` | Medio | buen uso de herramientas y más disponibilidad |
| `haiku` | Fácil | pequeños y rápidos |

Cada nivel es una lista ordenada: si el primero falla o llega a su límite, pasa solo al siguiente, que suele ser de otro proveedor para que no caigan a la vez. Ollama Cloud va primero porque OpenRouter solo te da 50 peticiones gratis al día. También puedes pedir uno a mano con `libre/<nivel>` o `libre/<modelo>`, o fijar el primero desde el panel.

## El panel `/modelos`

- Arriba: cómo sale esta sesión (gratis, por el router o directa a Anthropic) y el modo general, con el paso automático (teclas `l`, `a`, `p`).
- «Quién hace qué»: qué modelo atiende cada dificultad, el orden de uso y, si alguno está en pausa, por qué y hasta cuándo, en llano (teclas `1`, `2`, `3`).
- Pulsar un modelo lo pone el primero de su nivel; otra vez, lo suelta.
- `v` cambia a las listas por categoría, de mejor a peor, con cuáles son gratis hoy.

El mod también da dos herramientas que Claude puede usar en una sesión normal:

- `consultar`: manda un texto a un modelo gratis (nivel o modelo a elegir) y devuelve su respuesta. Sin herramientas.
- `agente_libre`: lanza una sesión completa de `claude-libre` y devuelve su resultado. Por defecto solo puede leer y buscar; con `permisos: edicion` también escribe y ejecuta comandos **sin pedirte permiso**, así que solo para tareas acotadas y carpetas de prueba.

## Qué esperar (medido el 18-10-2026 con tus claves)

- **Ollama Cloud** (plan gratis, clave de opencode): 7 modelos funcionan: `beam`, `gpt-oss:120b`, `gpt-oss:20b`, `nemotron-3-nano:30b`, `nemotron-3-super`, `nemotron-3-ultra`, `gemma4:31b`. DeepSeek, GLM, Kimi y MiniMax piden pagar.
- **OpenRouter** (variable `OPENROUTER_API_KEY`): 19 modelos `:free`, pero tu cuenta no tiene créditos comprados, así que solo **50 peticiones gratis al día**. Con Claude Code se gastan en minutos; el router espera horas si llega al tope. `inkling` e `inkling-small` dan 403: OpenRouter solo los deja usar desde apps que tiene en su lista, y el router no se hace pasar por ninguna.
- **OpenCode Zen**: sus modelos gratis solo funcionan dentro de la app opencode (ya la tienes).
- **ChatGPT**: tu plan gratis de Codex no trae clave de API, así que no entra en el router.
- Los modelos gratis son bastante más flojos que Opus como agentes: las cifras y sus fuentes están en [listas/](listas/README.md).
- Los planes gratis pueden registrar o entrenar con lo que envíes. No pases claves ni secretos por ellos.
- Antes de enviar nada a un proveedor gratis, el router quita el bloque de git status que Claude Code añade (rama, tu usuario de git y nombres de archivos), y el lanzador quita del entorno las variables con claves o tokens.

## Plan B sin el router

Las dos apps ya instaladas usan sus propios modelos gratis, cada una a su manera:

- `opencode`: con los modelos `-free` de OpenCode Zen (DeepSeek V4.1 Flash, GLM 5.3 Flash, Nemotron…).
- `freebuff`: agente gratis de Codebuff pagado con anuncios de texto en su propia ventana. Según su README da MiMo, GLM 5.3 Flash, DeepSeek V4.1 Flash y GPT-6 Luna, y en EE. UU. una sesión al día de Gemini 4 Argon y otra de GPT-6.1 Sol. No tiene modo sin pantalla, así que no se puede usar como agente de Claude sin manejar su ventana a escondidas de sus anuncios: se usa a mano, en su propia ventana. Ojo: su README dice que puede guardar, usar para entrenar y vender lo que le envías.

## Lo que NO se ha verificado

- El paso automático cuando Anthropic dice que no quedan créditos: probado contra un Anthropic **simulado** (`tests/check_c8_auto_libre.py`). No se puede agotar tu plan a propósito.
- El modo `--hibrido` manda el token de tu suscripción por el router local hacia Anthropic. Anthropic no da soporte a usar Claude Code con modelos que no son suyos; no he visto una cláusula que lo prohíba con claves propias, pero este modo es opcional.
- El panel se ha probado con pruebas de texto y sesiones sin pantalla; no lo ha visto una persona en la terminal.
- Los límites del plan gratis de Ollama Cloud no son públicos: no sé cuántas peticiones al día aguanta.

## Si algo falla

- `claude-libre --estado` dice si el router vive. `python router/sondear.py` prueba en vivo cada modelo del catálogo (respuesta y llamada a herramienta). Cada prueba de un modelo de OpenRouter gasta 2 de tus 50 peticiones del día.
- Registro del router (sin contenido de mensajes): `~/.modelos-libres/peticiones.jsonl`.
- Error 429: el modelo llegó a su límite; espera o fija otro desde el panel.
- «prompt is too long»: la conversación no cabe en ese modelo; Claude Code la compacta solo.

## Añadir una clave o un proveedor

Guarda la clave en `~/.modelos-libres/claves.json`, por ejemplo `{"openrouter": "..."}`, nunca dentro del proyecto. El proveedor y sus modelos se declaran en `catalogo.json` (el router lo recarga solo). Por seguridad el router solo acepta proveedores por `https` y variables de entorno que acaben en `_API_KEY`.

## Deshacer todo

1. En `~/.claude/settings.json`, quita `;__HOME__\.claude\mods\modelos` de `CLAUDE_CODE_PLUGIN_DIRS` (o copia de vuelta `settings.json.bak.20261018-modelos`).
2. Borra `~/.claude/mods/modelos`, y `claude-libre.cmd` y `claude-libre` de `__HOME__\AppData\Roaming\npm`.
3. `claude-libre --detener` y borra `~/.modelos-libres`.

## Archivos

| Ruta | Qué es |
|---|---|
| `router/router.py` | el router (Python sin dependencias) |
| `router/sondear.py` | prueba en vivo de cada modelo |
| `lanzador/` | `claude-libre`, el perfil ligero y su prompt |
| `mod/modelos/` | el mod del panel (fuente; instalado en `~/.claude/mods/modelos`) |
| `catalogo.json` | proveedores, modelos y niveles |
| `listas/` | listas por categoría y claves que faltan |
| `docs/COMPATIBILIDAD.md` | qué existe en GitHub, riesgos y plan B |
| `investigacion/` | informes de la investigación y sus verificaciones |
| `tests/` | un comprobador por criterio (`check_c1` a `check_c9`) |
