# Contrato opencode (25-10-2026)

Pieza común entre el driver `opencode/oc.py`, el agente `~/.claude/agents/opencode.md`, el mod `mod/opencode`
y el panel del mod `mod/modelos`. Quien cambie algo de aquí lo cambia en las cuatro piezas.

## Qué es

opencode 1.2.27 (`__HOME__/AppData/Roaming/npm/opencode`, binario real
`.../npm/node_modules/opencode-ai/node_modules/opencode-windows-x64/bin/opencode.exe`) hace tareas de código con
modelos GRATIS. Claude Code lo usa como freebuff: el agente `opencode` (lector en `libre/rapido`, nunca Claude)
escribe el encargo, llama a `oc.py hacer`, espera y devuelve un informe corto. El hilo de Claude solo paga ese informe.

## Regla de dinero (dura)

Solo modelos de 0 $. `oc.py` rechaza cualquier id que no cumpla la lista blanca:
- termina en `-free` (opencode Zen gratis) o en `:free` (OpenRouter gratis), o
- es `opencode/big-pickle`, o
- está en `OLLAMA_GRATIS = {ollama-cloud/gemma4:31b, ollama-cloud/gpt-oss:120b, ollama-cloud/gpt-oss:20b,
  ollama-cloud/nemotron-3-ultra}`.
Nunca un `opencode/*` de pago (claude-*, gpt-*, gemini-*, glm-5.3 sin -free...). Siempre se pasa `-m` explícito.
Si un `step_finish` trae `part.cost > 0`: matar al instante, `ESTADO: error`, motivo `cobra`, y NO probar otro modelo.

## Modelos (fuente única: `router/potencia.py`, lista `OPENCODE`, ids `oc:<slug>` en `listas/potencia.json`)

Entrada en potencia.json: `"oc:glm-5.3-flash-free": {"proveedor":"opencode","nombre_lista":"GLM-5.3-Flash (Z.ai)",
"notas":{...como las fb:*...},"nombre_opencode":"opencode/glm-5.3-flash-free"}`.
Orden: nota `codigo-agentes` de mayor a menor, null al final. Lista inicial (nota de código conocida entre paréntesis):

| nombre_opencode | nota código |
|---|---|
| opencode/glm-5.3-flash-free | 32.8 |
| opencode/deepseek-v4.1-flash-free | 26.8 |
| opencode/beam-free | 3.0 |
| openrouter/nvidia/nemotron-3-ultra-550b-a55b:free | 0.5 (medido 25-10: único que funcionó, 30 s) |
| opencode/nemotron-3-ultra-free | 0.5 |
| opencode/big-pickle | null |
| opencode/mimo-v2.6-flash-free | null |
| opencode/nemotron-3.5-lightning-free | null |
| opencode/nemotron-3.5-super-vl-free | null |
| opencode/flint-40b-free | null |
| openrouter/google/gemma-4-31b-it:free | null |
| openrouter/nvidia/nemotron-3-super-120b-a12b:free | null |
| openrouter/cohere/north-mini-code:free | null |
| ollama-cloud/gemma4:31b | null |
| ollama-cloud/gpt-oss:120b | null |

`oc.py` lee esa lista de potencia.json (env `MODELOS_LIBRES_POTENCIA` o `<repo>/listas/potencia.json`); si no hay
entradas `oc:*`, usa la misma lista escrita dentro de oc.py.

## Archivos compartidos (carpeta `~/.opencode-mod/`, env `OC_HOME` la cambia en tests)

- `modo.json` → `{"modo":"off"|"auto"|"on","modelo":string|null}`. Sin archivo = `off`. Lo escriben el mod
  `opencode` y el panel `/modelos`; lo lee también el mod `freebuff`.
- `disponibles.json` → `{"<nombre_opencode>": {"ok":bool,"motivo":string,"hora":"YYYY-mm-dd HH:MM:SS","ts":ms,
  "segundos":number}}`. Lo escribe `oc.py` tras cada intento y cada `probar`. Motivos: `ok`, `cuota`, `402`,
  `no disponible`, `colgado`, `error`, `cobra`. Un modelo con `ok:false` y `ts` de hace menos de `OC_ENFRIAR_H`
  horas (por defecto 3) va al FINAL de la cadena (con y sin `--consola`; antes se quitaba y, si todos estaban enfriados, el trabajo acababa sin modelo); los `no disponible` (retirados) siguen fuera. Excepción: motivo `cobra` no caduca nunca (hay que borrarlo a mano).
- `trabajos/<id>/` → `estado.json`, `progreso.log`, `eventos.jsonl`, `logs.txt`, `final.md`, `leido`, `parar`.
  id = `YYYYmmdd-HHMMSS-<hex4>`.

## CLI `python "__MOTOR__\opencode\oc.py" ...`

- `hacer --cwd DIR (--archivo F | --texto T) [--modelo auto|<nombre_opencode>] [--plazo-min 40] [--max-s 540]`
  → lanza y espera. Si sigue vivo al agotar max-s imprime `ID: <id>` y `ESTADO: trabajando`. Al terminar imprime
  `ESTADO: hecho|plazo|parado|error`, luego (hecho) el contenido de `final.md` y `git status --short` (≤ 30 líneas)
  o (error) el motivo.
- `lanzar` (mismos args sin max-s) → imprime solo el id; el servidor corre aparte sin ventana.
- `esperar ID [--max-s 540]` → líneas nuevas de progreso.log y `ESTADO: ...` (igual que hacer).
- `parar ID` → mata por PID exacto (`taskkill /PID <pid> /T /F`) solo si el PID es nuestro; imprime JSON de estado.
- `estado [ID]` → con ID: JSON de estado.json. Sin ID: `{"modo":...,"modelos":[{"modelo","nota","ok","motivo",
  "hora"}],"trabajos":[últimos 5 {id,estado,modelo}]}`.
- `probar [--modelo X ...] [--fondo]` → tarea mínima («responde solo OK», carpeta temporal, silencio máx 45 s) por
  cada modelo de la lista blanca, de uno en uno; actualiza disponibles.json; imprime una línea por modelo.
  `--fondo` lo lanza aparte y vuelve al momento.
- Bajada de modelo (con y sin `--consola`): con `--modelo X` la cadena es X + el resto de la lista en su orden (sin X).
  Si X (o cualquiera) falla por error, colgado, cuota/402 (tras su espera y reintento), no disponible o clave
  caducada, se baja al siguiente; la línea de progreso acaba en «bajo a <modelo>» y final.md nombra el que hizo el
  trabajo. Sin modelos que queden: `parado` (antes, con un fijo sin `--consola`, `error`). Un coste > 0 sigue cortando
  el trabajo con `error` y sin probar otro. Un id fuera de la lista blanca se rechaza igual.
- Nota de herramientas: el texto de cada trabajo NUEVO (`--texto`, `--archivo`, `encargo.md`) pasa una vez por
  `consola/nota_cli.py` (`con_nota`): si menciona un harness cli-anything instalado se añade una nota y se copia su
  SKILL.md a `<cwd>/.free/` (excluido de git por `.git/info/exclude`). El archivo original nunca se modifica (la nota va
  en la copia del driver); no se repite en reintentos; si el módulo no carga, el trabajo sigue sin nota.
- `modelos` → JSON de la lista blanca ordenada con nota y disponibilidad.

Marcas en progreso.log y salida: `HH:MM:SS <línea>`, `[oc] modelo: <id>`, `[oc] <id> descartado: <motivo>`.
Estados finales: `hecho`, `plazo`, `parado`, `error`; intermedio `trabajando`. El resultado va en `ESTADO:`, no en
el código de salida.

## Cómo corre un intento (medido el 25-10)

- `opencode.exe run --format json --print-logs -m <id> --title oc-<id> <mensaje>` con cwd = DIR, stdout →
  eventos.jsonl, stderr → logs.txt, sin ventana. Encargo largo: `-f <archivo>` y mensaje corto que lo señala.
- Env del hijo: `OPENCODE_CONFIG_CONTENT={"autoupdate":false,"share":"disabled","permission":{"external_directory":
  "deny","doom_loop":"deny"}}` (comprobar con una ejecución real que opencode lo acepta; si alguna clave rompe,
  quitarla).
- DINERO, medido 25-10: sin `small_model`, opencode genera el título de la sesión con `anthropic/claude-haiku-4.5` por
  OpenRouter (de pago; con la cuenta sin créditos falló, con créditos habría cobrado). `oc.py` pasa `--title` y además
  pone `small_model` = el mismo modelo gratis en `OPENCODE_CONFIG_CONTENT`: con eso, 0 peticiones a haiku (probado con
  `scratchpad/sonda_cfg.py`, 2 vs 0). No quitar ninguna de las dos protecciones.
- ESCRITURA, medido 25-10: en una carpeta sin `.git` propio, opencode toma como proyecto el repo del home
  (`__HOME__`) y el modelo podía escribir en cualquier ruta bajo él (`.claude`, memoria…); un lector gratis llegó a
  sobrescribir `PLAN.md`. `oc.py` pasa ahora `permission.edit = {"*":"deny","**/<últimas 3 carpetas del cwd>/**":"allow"}`
  y `bash` sin `rm`, `del`, `git` que deshace, `taskkill`, `kill` (`BASH_PROHIBIDO`). El patrón con la ruta absoluta NO casa
  (bloqueó hasta lo de dentro); el relativo sí. Hueco que queda: el bash puede escribir donde quiera (p. ej. `python -c`);
  lo importante se trabaja en una copia, nunca en la ruta instalada de una app.
- LECTOR, medido 25-10: los lectores gratis (Gemini Flash-Lite) a veces ignoran la línea `Modelo:` (los 4 trabajos de la
  prueba salieron con `auto`), lanzan el mismo trabajo dos veces o hacen ellos mismo la investigación sin pasar por oc.py.
  Por eso `oc.py` y el mod no deben depender de que el lector obedezca.
- Cuotas gratis, medido 25-10: OpenRouter `:free` = 50 peticiones/día en total («free-models-per-day», un run de 6
  pasos gasta 6; con 10 $ de crédito pasa a 1000); Zen `*-free` = «Free usage limit reached»; Ollama Cloud = «monthly
  usage limit». Las pruebas de ese día agotaron las tres. Las tres se reinician solas (OpenRouter a las 00:00 UTC).
- Eventos (una línea JSON cada uno, todos con `type`, `timestamp`, `sessionID`): `step_start`, `tool_use`
  (`part.tool`, `part.state.status`, `part.state.input`, `part.state.output`), `text` (`part.text`, respuesta final
  entera), `step_finish` (`part.reason` `tool-calls`|`stop`, `part.cost`, `part.tokens`), `error`
  (`error.data.message`, `error.data.statusCode`). Con error el proceso sale con rc 0.
- Trampa: con «Free usage limit reached» (Zen) o «monthly usage limit» (Ollama) opencode reintenta EN SILENCIO sin
  emitir eventos ni salir. Por eso: leer logs.txt y cortar al ver esos textos, y cortar si no hay evento en
  `OC_SILENCIO_S` (90 s). Cortar = matar por PID, apuntar en disponibles.json y pasar al siguiente modelo (modo auto).
- Reintento con otro modelo tras cambios a medias: al mensaje se le añade «Puede haber cambios de un intento
  anterior: mira git diff antes de empezar».
- Exe real (23-11, opencode 2.2.5): `binario()` busca OC_BIN, `REAL`, `REAL_NUEVO` (`@opencode/cli/bin/opencode.exe`) y el .exe al que llama el shim .cmd del PATH; el shim solo si nada existe (cmd.exe corta la línea en el primer salto y opencode arranca con su modelo por defecto, fuera de la lista blanca).
- Mensaje nunca multilínea en el argv: con salto de línea (o con `" & | < > ^ % !` si el binario es .cmd) el texto completo va en un archivo (`encargo.md` del trabajo, o `mensaje.md` en dlogs) y se manda MENSAJE_ADJUNTO con `-f`; con adjunto previo el mensaje se aplana a una línea.
- Guarda de arranque: sin ningún evento JSON y con `> agente · modelo` en los logs distinto del pedido, motivo `arranque`: el trabajo acaba en `error` («no arrancó con el modelo pedido»), sin marcar ni enfriar el modelo y sin bajar por la cadena.
- Permisos medidos: `run` no se cuelga pidiendo permiso; lo que da `ask` se rechaza solo. Dentro del repo git edita
  y ejecuta sin preguntar.

## Mods

- Mod `opencode` (`mod/opencode`, instalado en `~/.claude/mods/opencode`): `/opencode on [modelo]|off|auto|estado|
  probar`. Por defecto `off` (regla del usuario 25-10: nada gratis salvo que lo pida). En `agent.spawn`, con modo on (o
  auto y el mejor opencode disponible tiene más nota que el mejor `listo` del router en `codigo`), un agente de código
  (constructor, o general-purpose que cerebro marcó código) pasa a `subagentType:'opencode'`, `model:'libre/rapido'`,
  prompt `Modelo: <id|auto>\n\n<encargo>`. Sin router: aviso y sigue en Claude. Si freebuff está en `on` y opencode
  no, opencode cede. Si opencode está en `on` y freebuff no, freebuff cede (cambio pequeño en `mod/freebuff`).
- Mod `modelos`: el agente `opencode` va SIEMPRE a `libre/rapido` (como freebuff), se deniega sin router y nunca
  cae a Claude tras un 429 (turn.step). El panel pone los modelos opencode en la caja CÓDIGO junto al router y
  freebuff, ordenados por nota; filas `quien:'opencode'` con estado sacado de disponibles.json.
