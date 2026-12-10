# freebuff/fb.py — freebuff como agente, sin ventana

freebuff (npm global, sesión ya iniciada) no tiene modo sin pantalla: `fb.py` lo abre en una ConPTY oculta
(pywinpty), lee su TUI con pyte y lo maneja con el teclado desde un proceso servidor sin consola
(`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`).

Dependencias: `python -m pip install --user pywinpty pyte` (si faltan, `fb.py` lo dice y sale).

```
python freebuff/fb.py lanzar --cwd DIR --texto "..."  [--modelo auto|"Nemotron 3.5 Lightning"] [--plazo-min 50]
python freebuff/fb.py lanzar --cwd DIR --archivo TAREA.md
python freebuff/fb.py esperar ID [--max-s 540]   # progreso nuevo + «ESTADO: trabajando|hecho|plazo|parado|error»
python freebuff/fb.py parar ID
python freebuff/fb.py estado [ID]                # sin ID: horas que quedan (abre y cierra sin escribir)
```

Cada trabajo vive en `~/.freebuff/trabajos/<id>/`: `estado.json` (modelo, descartados con motivo, PIDs,
`sesion_cerrada`), `progreso.log` (líneas de trabajo con hora, sin anuncios ni adornos), `pantalla.txt` (última
pantalla), `final.md` (respuesta final). Un agente llama a `esperar` en bucle hasta `hecho`.

Escalera (`--modelo auto`): GLM 5.3 Flash → DeepSeek V4.1 Flash → Glyph Cluster → MiMo v2.6 Flash Fast →
Solar Pro 4 → Nemotron 3.5 Lightning → MiMo v2.6 Flash Slow. Salta Paid plan y lo que cueste más horas de las que
quedan; si freebuff rechaza («Not enough hours»), Esc, siguiente modelo y reescribe la tarea. Al acabar manda
`/end-session` y cierra freebuff por PID exacto. Horas (medido 22-10): cada tarea gasta al menos 1 h del saldo;
para empezar, el saldo debe cubrir el multiplicador (GLM 4 h, DeepSeek 3 h). Nemotron no gastó horas.

PIDs: `estado`, `esperar` y `parar` solo matan un PID guardado si sigue siendo del trabajo (imagen cmd/node/
freebuff/python y creado entre `inicio` y 10 min después); si no se puede confirmar, el trabajo queda en `error`
«proceso perdido» y no se mata nada.

Notas: desde Git Bash, «/model» en argv se convierte en ruta (aquí se escribe al pty desde Python); la consola
cp1252 rompe con los caracteres de la TUI (`fb.py` imprime en UTF-8). Los anuncios no se quitan: solo no se copian.

## Modo consola (`--consola`, el de las pestañas `/freebuff`)

`consola/consola.py` lanza `fb.py lanzar --consola ...` y lee sus archivos. Aquí solo se usan modelos a **0 h** de saldo.

**Modelos a 0 h** (`MODELOS_0H`, medido el 28-10 con 5 h de saldo antes y después de probarlos), **de más a menos
potente** (regla del usuario, 23-11): Glyph Cluster, Solar Pro 4, Nemotron 3.5 Lightning y Solar Mini 4 (respondieron «ok» en
34-38 s sin gastar horas). `modelos_en_orden`: primero los no enfriados por potencia y al final los enfriados (cola
larga, saturación, cuota; 15 min), también por potencia; la rapidez medida se apunta pero ya no ordena. **GPT-6.1 Terra no**: es Paid plan (su nombre ocupa 2 líneas en el
selector y `precio()` lo leía como 0x; ahora mira todo el bloque del modelo). Nunca Claude/Sonnet/Opus/Haiku: si
freebuff pide pasar a uno («takes N hours…», «Falling back to Claude Sonnet») se pulsa Esc, no se confirma y cuenta
como fallo de ese modelo. Solo se confirma un diálogo de cambio de sesión que dice «0 hours» y no nombra a Anthropic.

**Cuota, 429, «at capacity», retirado a media tarea.** Un modelo que falla se trata así:
1. 1.ª vez: espera lo que diga el aviso («retry in 44s», «try again in 2 minutes»; tope 120 s; sin número, 20 s) y
   reintenta **el mismo modelo en la misma conversación** (cierra la sesión con `/end-session`, vuelve a elegirlo y
   manda «Continúa con la tarea anterior…», no el encargo otra vez).
2. 2.ª vez, o si está retirado (410 / «no longer available»; ahí no se espera): lo descarta
   (`descartados[modelo] = "cuota (…)" | "no disponible: …" | "retirado (…)"`) y sigue con el siguiente de `MODELOS_0H`,
   otra vez con «continúa». Los motivos se apuntan en `estado.json`.
   Lo mismo con «el modelo no dio una respuesta útil» (recuadro Error): 1 reintento del mismo mensaje y, si falla, baja al
   siguiente modelo (antes acababa en `error`).
   **Excepción, política de uso** (medido 23-11): si freebuff no envía el mensaje porque lo repetiste («breaks the usage
   policy… counts as strike N today»), NO se reintenta ni se cambia de modelo: `error` con el aviso «freebuff bloqueó el
   mensaje por su política de uso (strike N de hoy): no se reintenta ni se cambia de modelo» (con y sin `--consola`).
3. No queda ninguno: `estado: parado`, `aviso` de UNA línea (≤ 240 caracteres, «sin modelo gratis: …») y `final.md` =
   el aviso + «Lo que llevaba hecho:» con las últimas 40 líneas de trabajo. Nunca «hecho» sin respuesta.

**La cola de freebuff** (medido 28-10): los modelos gratis hacen cola en CADA llamada del agente («busy — you're #37 in the
queue (about 28s)… Still in the queue: #26…»). El «about» miente: Nemotron tardó 4 min con #47 → #17, y un encargo de una
línea 162 s. `fb.py` la trata como espera: línea `esperando: <modelo> en la cola de freebuff (puesto #N) · quedan S s`
cada 10 s y su tiempo suma a `espera_cuota_s` (no cuenta contra el plazo). Si la cola dura más de `COLA_MAX_S` (45 s) o
promete más de 120 s y queda otro modelo de 0 h, se cambia de modelo (descartado como «no disponible: en la cola de
freebuff (demasiado larga)») con la misma conversación; si es el último modelo, se espera.

**`progreso.log`** (sin anuncios; los anuncios de freebuff ni se quitan ni se leen):
```
paso 1 · abre freebuff · 0 s
paso 2 · modelo: Nemotron 3.5 Lightning · 14 s
paso 3 · manda la tarea · 15 s
paso 4 · Create hola.txt · 31 s              ← cada «• acción» de freebuff, S = segundos desde que empezó el trabajo
Nemotron 3.5 Lightning dio cuota: espero y reintento en la misma conversación ← (paso N · … · S s)
esperando: Nemotron 3.5 Lightning pidió esperar 44 s por cuota · quedan 30 s    ← cada 10 s
paso 9 · respuesta lista · 63 s
terminó en 1 min 4 s
```
Cada línea lleva la hora delante (`HH:MM:SS`). El texto del asistente sale tal cual, sin adornos.

**`estado.json`** (campos nuevos o que cambian en `--consola`): `horas_inicio` y `horas_fin` (el saldo que enseña la
pantalla de freebuff al empezar y al acabar), `catalogo` ({modelo: «0x»|«3x»|«Paid plan»}, como siempre),
`espera_cuota_s` (suma de esperas por cuota, s; 0 si nada), `segundos` (duración total del trabajo), `espera`
({modelo, segundos, motivo, hasta} mientras espera) y `fase: "esperando"` durante la espera. **El resultado
(`estado: hecho|parado|error`, `fin`, `segundos`, `final.md`) se publica antes de cerrar la sesión de freebuff**
(el cierre tarda hasta 30 s); `fase` pasa a `fin` y se apunta `horas_fin` cuando freebuff ya está cerrado y la carpeta
suelta. `final.md` sale entera: si la respuesta es más larga que la pantalla de la ConPTY (200 filas), se recompone con
las líneas ya emitidas.

**Fallos provocados a propósito** (solo pruebas, en una copia). Si existe `simular.json` en la carpeta de trabajos de
`fb.py` (`FB_TRABAJOS`, `CONSOLA_FB_TRABAJOS` o `~/.freebuff/trabajos`), `fb.py` lo lee en cada intento y simula el
fallo **sin llamar al modelo real en ese intento** (el encargo queda sin enviar y el siguiente intento lo manda):
```
{"cuota": "Nemotron 3.5 Lightning", "espera_s": 5}   el 1.er intento de ese modelo da 429 «retry in 5s»; espera y reintenta
{"retirado": "Nemotron 3.5 Lightning"}                 410 siempre: se descarta sin esperar y sigue el siguiente
{"todos": true, "espera_s": 5}                         todos los modelos dan 429 siempre: acaba parado con aviso
{"todos": true, "tras_pasos": 3, "espera_s": 1}         el primer modelo trabaja DE VERDAD hasta el paso 3 del progreso
                                                       (cuentan «abre freebuff», «modelo:», «manda la tarea»…) y desde ahí todo da 429

Tiempos en el progreso: «16 s» bajo 1 min, «1 min 42 s», «1 h 2 min» (también esperas y cuentas atrás).
```
Va por archivo y no por variable de entorno porque `consola.py` lanza el servidor por WMI (no hereda el entorno): por
eso `lanzar` también le pasa la carpeta con `fb.py --trabajos DIR _servir ID`. Cada intento simulado apunta
«simulado: <modelo> devolvió 429|410» en progreso.log.

Checks: `tests/check_fb_consola.py` (sin red ni freebuff real; incluye todo lo de este apartado), `tests/check_fb_parseo.py` y `tests/check_fb_escalera.py` (sin red), `tests/check_fb_vivo.py` (freebuff
real con Nemotron, no gasta horas).

---

## freebuff/reparar.py — Diagnóstico y reparación del sistema

Permite al usuario diagnosticar y arreglar el sistema de modelos gratis y freebuff SIN cerrar la sesión de Claude Code.
Reutiliza `fb.py` (importa `pid_vivo`, `matar_si_nuestro` via `sys.path.insert`).

```
python freebuff/reparar.py [diagnostico] [--arreglar] [--horas]
```

Por defecto solo diagnostica. Cada comprobación imprime `OK  <qué>` o `FALLA <qué> -> <comando o paso exacto>`.
Termina con `RESUMEN: n ok, m fallan` y sale con código 0 si no falla nada, 1 si algo falla.

**Comprobaciones:**
1. `pywinpty` y `pyte` importables. Arreglo: `python -m pip install --user pywinpty pyte`.
2. `freebuff` en el PATH (`shutil.which` de `freebuff.cmd` o `freebuff`) y `freebuff --version` imprime algo (timeout 60 s).
3. Router vivo: GET `http://127.0.0.1:8795/_libre/estado` (timeout 5 s) devuelve JSON. Arreglo: `python lanzador/claude_libre.py --router` (subprocess, raíz del proyecto, sin ventana).
4. Mods instalados al día. Pares (fuente → instalado): `mod/modelos` → `__HOME__\.claude\mods\modelos` y `mod/freebuff` → `__HOME__\.claude\mods\freebuff`. Compara byte a byte `hooks/` (todos) y `.claude-plugin/plugin.json`. Ignora `types/` y `node_modules`. Si difieren, `FALLA` e indica cuáles; con `--arreglar` copia fuente → instalado SOLO esos archivos (`shutil.copy2`) y avisa «Claude Code recarga el mod solo; si no, escribe /reload-plugins».
5. `__HOME__\.claude\settings.json` tiene en `env.CLAUDE_CODE_PLUGIN_DIRS` las rutas `mods\modelos` y `mods\freebuff`. NO lo modifica nunca, ni con `--arreglar`: solo dice qué línea falta.
6. Agente `__HOME__\.claude\agents\freebuff.md`: frontmatter con `tools:` que incluya `Bash` y `Write`, y el cuerpo menciona `fb.py" hacer` o `fb.py hacer`.
7. Trabajos huérfanos: en `~/.freebuff/trabajos/*/estado.json` (respeta `FB_TRABAJOS`), los que están en estado `trabajando` pero cuyo `servidor_pid` ya no es vivo (`pid_vivo`) → `FALLA «trabajo <id> huérfano»`. Con `--arreglar`, escribe `"estado": "error"` y `"error": "proceso perdido"`; NO mata procesos.
8. Opcional con `--horas`: ejecuta `python freebuff/fb.py estado` (timeout 120 s) e imprime las horas que quedan.

**Test:** `tests/check_reparar.py` (imprime `COMPROBADOS 4`, falla con `assert`). Prueba con carpetas temporales:
- (a) comparar mods detecta archivo distinto y con `--arreglar` lo copia.
- (b) `estado.json` con `trabajando` y PID inexistente se marca huérfano y con `--arreglar` queda en `error`; PID del test NO se marca.
- (c) `settings.json` de prueba sin ruta de freebuff da `FALLA` y el script nunca lo modifica (compara antes/después).
- (d) `python freebuff/reparar.py` real sale con código 0 o 1 y la salida acaba con `RESUMEN:`.
## Respuesta, tiempos y simulación (fix1, 28-10)

- **`final.md` sale de los datos de freebuff, no de la pantalla.** freebuff 0.2.34 guarda cada conversación en
  `~/.config/manicode/projects/<última carpeta del cwd>/chats/<id>/chat-messages.json` (medido leyendo los chats de hoy):
  mensajes `user` y `ai`; cada `ai` lleva `blocks` con `text` (`textType` `reasoning` = pensamiento, `text` = respuesta) y
  `tool` (`toolName`, `input`, `output`), y `metadata.isComplete` / `completionTime`. `fb.py` toma los bloques `text` que no son
  pensamiento tras la última herramienta de las respuestas a ESTE encargo (tablas y enlaces tal cual); espera hasta 15 s a
  que el chat esté completo; si el archivo no está, usa la pantalla como respaldo.
- **El progreso solo cuenta lo de ESTE mensaje**: al mandarlo, lo que ya hay en pantalla (la tarea anterior de una
  conversación `--continue`) cuenta como ya emitido. El texto crudo del asistente y su «Thinking» no van al progreso, solo los pasos.
  «Lo que llevaba hecho» de un parado sale de esas mismas líneas.
- **Tiempo de cada trabajo**: `estado.json` lleva `inicio_respuesta` y `fin_respuesta` (epoch s: id `ai-<ms>-…` del mensaje del
  asistente + `completionTime`), para saber cuándo acabó aunque el chat siga creciendo con los trabajos siguientes.
  `segundos` y la línea `terminó en X` siguen como antes; la pestaña (mod) ahora pinta «terminó en X» DESPUÉS de la respuesta.
- **Escribir fuera de la carpeta**: freebuff 0.2.34 no tiene ningún modo ni opción para limitar la escritura al proyecto (ni en
  `settings.json` ni en el README; su `write_file` escribió fuera de la copia sin pedir permiso). `fb.py` lo detecta mirando las
  herramientas de escribir del chat (`write_file`, `str_replace`…): si alguna ruta queda fuera del cwd, pone
  `escribió fuera de la carpeta: <ruta>` en `final.md`, en progreso.log y en `estado.aviso` (+ `escrituras_fuera`). No borra nada.
  Lo que se escriba por la terminal (`run_terminal_command`) no se detecta.
- **Lo simulado dura mientras dure `simular.json`**: el estado de la simulación (modelos dados por retirados, cuotas simuladas
  ya gastadas) va a `simulado_estado.json` en la misma carpeta, nunca al estado real. Un modelo retirado por la simulación se
  salta sin apuntarlo en los trabajos siguientes; al quitar `simular.json` deja de contar, y un `simular.json` distinto empieza
  de cero (el estado guarda la huella del archivo).

### Conversación que sigue y fin por el chat (29-10)
- `isComplete`, `completionTime` y `credits` van en el propio mensaje `ai` de `chat-messages.json` (no en `metadata`; antes se
  leían mal y nunca salía «completo»: de ahí los 15 s de espera y `fin_respuesta` sin hora).
- Con `--continue`, freebuff abre una carpeta de sesión nueva (casi vacía, solo `log.jsonl`) pero escribe en la del chat que se
  continúa. `localizar_chat` busca entre los chats tocados desde que empezó el trabajo el que contiene ESTE mensaje (por el texto del
  usuario, el más reciente primero); su id queda en `estado.json` como `chat_id` (`sesion` sigue siendo la carpeta nueva).
- El final se detecta por el chat (`chat_terminado`: último mensaje = asistente, `isComplete`, con texto y creado después del
  envío), sin esperar a que la pantalla se quede quieta; `final.md`, `fin` y `hecho` se publican entonces y el cierre de la sesión
  de freebuff va después. Si no hay chat, vale la pantalla como antes. Fixture de test: `tests/fixtures/fb_chat_continuar/`
  (chat real del 29-10 recortado, sin ids de llamada ni metadata).

### Escrituras por la terminal (29-10)
`run_terminal_command` también escribe fuera de la carpeta (medido: `mkdir -p … && echo hola > /c/…/mp-fb2-fuera/fuera.txt`). Por cada
comando del chat de ESTE mensaje, `escrituras_terminal` busca destinos de escritura fuera del cwd (rutas absolutas `C:\…`, `/c/…`
o con `..`): redirecciones `>` `>>`, `tee`, `cp`, `mv`, `mkdir`, `touch`, `rm`, `New-Item`, `Set-Content`, `Out-File`,
`Copy-Item`, `Move-Item`… → `escribió fuera de la carpeta: <ruta>` (final.md, progreso.log y `estado.aviso`). Si escribe por otro
camino (python `open(…,'w')`, `sed -i`…) con una ruta fuera → `puede haber escrito fuera de la carpeta: <comando corto>`. Cada
comando sale además como `paso N · terminal <comando corto> · S s` (S = segundos del trabajo al listarlo, al acabar). De mejor
esfuerzo: un comando que escriba por un camino no reconocido no se detecta. Fixture: `tests/fixtures/fb_chat_fuera/`.

### Velocidad: orden vivo, colas cortas, enfriar (29-10)
- **`~/.freebuff/rapidez.json`** (`FB_RAPIDEZ` en pruebas): `{"modelos": {modelo: {"seg": lo que tardó la última vez que respondió,
  "fallo_hasta": epoch}}}`. Tras un trabajo `hecho` se apunta `seg` (desde que se mandó el mensaje hasta la respuesta) del modelo que
  respondió. `modelos_en_orden()` ordena `MODELOS_0H` así: primero los medidos, de menos a más segundos; luego los sin medir en su
  orden de calidad; al final los enfriados. `elegir_modelo_consola` y `buscar_candidatos` lo usan. **Lo simulado nunca se apunta**
  (con `simular.json` presente no se escribe nada).
- **Enfriar 15 min** (`ENFRIAR_S`): un modelo que cae por cola larga, saturación («at capacity») o cuota definitiva (2.º fallo) pasa
  al final del orden, para que los trabajos siguientes no vuelvan a esperar por él. Una saturación ya no espera ni reintenta el mismo
  modelo: cambia al momento (la cuota 429 sigue esperando lo que diga el aviso y reintentando una vez).
- **Cola de freebuff**: `COLA_MAX_S` 15 s; un puesto mayor que `COLA_PUESTO_MAX` (#10) o más de 120 s anunciados se abandonan al
  momento si queda otro modelo de 0 h. La cuenta atrás no se congela: si el «quedan N s» de freebuff no cambia, la línea pasa a
  `esperando: <modelo> en la cola de freebuff (puesto #N) · llevas X s esperando`.
- **Cambiar de modelo**: `barrer` guarda el orden del selector (`orden_selector`) y `ir_a` va por el lado corto (arriba o abajo) en
  vez de hasta 45 pulsaciones de 0,4 s.

### Cola que la pantalla no enseña (29-10)
En n1 la cola de Nemotron duró 37 s sin ninguna línea en la pantalla (el «busy — you're #44 in the queue (about 39s)…» solo estaba
en el chat, como razonamiento del mensaje del asistente). `_texto_cola_chat` lee también el último mensaje de este envío de
`chat-messages.json` (solo si el archivo cambió) y `_vigilar_cola` usa la cola de la pantalla o la del chat: cuenta atrás,
suma a `espera_cuota_s` y abandono por puesto > #10. De mejor esfuerzo: si freebuff solo escribe el chat al acabar el mensaje,
no se ve antes. Al terminar, si la cola seguía abierta se cierra y se suma.

### 0 h solo si se vio 0x, arranque medido y avisos limpios (29-10, 4.ª franja)
- **Regla de 0 h**: un modelo solo se elige si el catálogo leído EN ESE trabajo lo da a 0x. El catálogo se guarda en `estado.json` cada vez
  que se lee un precio (barrido o búsqueda), y `ir_a` vuelve a leer el precio de la fila justo antes de pulsar Intro: si ya no es 0x (o
  no se ve) no se elige (`cuesta Nx` en `descartados`). (En el trabajo 20261029-130330-9ccf Glyph se halló por la búsqueda directa pero el
  catálogo guardado no lo traía: ahora sí.)
- **Dónde se iban los segundos** (medido en real, saldo 5→5): abrir freebuff 3,8 s, leer el saldo 3,1 s, leer el selector 11 s. Los 75 s
  eran el caso en que el barrido se salta modelos: buscar cada candidato con `localizar` (hasta 18 s cada uno) + un 2.º barrido lento.
  Ahora, si falta un candidato, se hace UN barrido más (0,5 s por modelo) que suma a lo leído. `estado.json` lleva `arranque_s`
  ({fase: segundos}) y `progreso.log` una línea viva cada 10 s en lo lento: `abriendo freebuff · 20 s`, `leyendo el saldo · …`,
  `leyendo modelos · …`.
- **Avisos limpios**: `limpiar_motivo` deja una frase por modelo, sin restos de pantalla («Enter: retry», «Esc: …», «Es…» cortado);
  «The operation timed out» pasa a «se agotó el tiempo de espera».

### Guardas de precio (30-10, T11 motores-perfectos)
- **Qué pasó** (trabajo 20261030-103833-f530, copia en `tests/fixtures/f530/`): el catálogo salió todo a 0x (también GLM 5.3 Flash, GPT-6 Luna,
  DeepSeek V4.1 Flash), se eligió Glyph Cluster (hoy 1x), se mandó la tarea y el saldo bajó de 5 h a 4 h. **Causa**: `precio()` devolvía 0 cuando
  NO había línea de precio bajo la fila (fila a medio dibujar, recortada), y el 0x de `ir_a` se releía con el mismo parser. Ahora `precio()` da
  `None` (desconocido) salvo que vea `Nx`, `Paid plan` o la marca de los gratis («May use data for AI training», «Preview model», «Free while…»);
  `None` no entra al catálogo (y la pantalla queda en `selector_dudoso.txt` del trabajo). La pantalla exacta del selector de f530 no quedó
  grabada (`pantalla.txt` es la final): el fallo se reproduce con las pantallas reales del selector con la línea de precio en blanco.
- **Coherencia**: si un modelo visto ≥ 1x o Paid plan en los catálogos guardados de las últimas 6 h (`precios_previos`) sale ahora 0x, o dio dos
  precios en el mismo trabajo, se relee el selector entero una vez; si sigue incoherente no se elige ninguno (`SinModelo`, «precio dudoso»).
- **Dos lecturas**: `ir_a` lee la fila 2 veces con la pantalla quieta, sale de la fila y vuelve, y lee otras 2; las dos tienen que decir 0x.
- **Antes de mandar** (`_guarda_envio`, dentro de `mandar`): horas del saldo leídas, modelo en `MODELOS_0H` y el pie de freebuff (línea bajo el
  recuadro de entrada) dice ese modelo. El pie NO enseña el multiplicador: solo el nombre. Si falla: no se escribe la tarea, línea
  «precio dudoso: no mando la tarea con X (…)» en `progreso.log`, y se pasa al siguiente modelo o el trabajo queda `parado` con aviso.
- `descartados` guarda los motivos ya limpios (`limpiar_motivo`). El agente `freebuff` usa `hacer … --consola` (misma vía de 0 h).
- Check: `tests/check_fb_catalogo.py`.
