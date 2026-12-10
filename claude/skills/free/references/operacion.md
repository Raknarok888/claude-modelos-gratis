# Operación de /free — material movido íntegro desde SKILL.md

Léelo cuando toque: filas de órdenes /freebuff y /modelos, modelos que quedan, apartar modelos, Freebuff, arreglar sin cerrar la sesión, trabajo largo de código, y cómo se combina con otras skills. Nota: OpenRouter se retiró el 26-10 (ver «Retirados el 26-10»); no usarlo como activo.

## Filas de órdenes (/freebuff y /modelos)

| `/freebuff on` / `off` / `estado` | mod `freebuff`: encendido, cada `constructor` se lanza como agente `freebuff` |
| `/freebuff auto` | cada `constructor` lo hace el más potente: el mejor modelo LIBRE del router en código o el mejor de freebuff que quepa en sus horas, por nota publicada (`listas/potencia.json`) |
| `/modelos orden potencia` / `fiable` / `estado` | potencia: cada nivel del router va del modelo con más nota al de menos, saltando los caídos al siguiente (de otro proveedor); fiable: el orden medido por el banco propio. `estado` enseña la cadena viva |
| Panel `/modelos`, caja «Código» | router y freebuff en una lista por nota, «Ahora iría a: …», horas de freebuff. Pulsar un modelo lo fija (uno de freebuff = siempre freebuff con él; otra vez lo suelta a auto). `f` cambia freebuff apagado→automático→siempre, `h` mira las horas (`fb.py estado`), `o` cambia el orden. El modo vive en `~/.freebuff/modo.json`, que comparten los dos mods; las horas, en `~/.freebuff/horas.json`, que escribe `fb.py` |

## Modelos que quedan, orden y apartar modelos

**Qué modelo sirve cada nivel lo dice `modo_free` estado**, que ya descuenta los caídos. Aquí no hay
lista fija: el 22-10 la de esta tabla tenía de primeros a gemini38-flash (80 % de fallos) y gpt-oss-120b
(92 %), y los dos se retiraron el 26-10. Para cambiar el orden, edita `niveles` en
`__MOTOR__\catalogo.json`; el router lo relee solo.

**Modelos que quedan (26-10).** Solo los que respondieron en las pruebas del 25-26/10. Lista y porqué en
`references/modelos.md`.
- **Router, 7:** nemotron-ultra-nvidia, glm53-nvidia, gemini35-flash-lite, qwen36-27b-ovh, qwen35-397b-ovh,
  qwen38-27b-ovh (fuera de los niveles: lento) y dots3-note.
- **Orden:** `config.orden` es `fiable`, es decir, por aciertos medidos y no por nota publicada. Los potentes de código
  van arriba: codigo empieza por Nemotron 3 Ultra y razonar por Flash-Lite (quien construye no juzga). `dificil` empieza
  por GLM-5.3.
- **opencode, 3:** las vías NVIDIA (GLM-5.3, Nemotron 3 Ultra) y Google (Flash-Lite).
- **freebuff:** sus 7, sin tocar.
- **Retirados el 26-10:** 24 del router y 16 de opencode: todo OpenRouter menos dots3-note, todo Ollama, DeepSeek V4.1
  por NVIDIA, Gemini 3.8 Flash, GLM-4.7-Flash, y OpenCode Zen gratis. El motivo de cada uno y cómo volver a ponerlo está
  en `__MOTOR__\listas\retirados-2026-10-26.json`.
- **Revisar al empezar noviembre:** Ollama, que tiene límite mensual.

La lógica de medición (medidor, sesgos, mirar el futuro) y lo privado se quedan en Claude: los gratis aciertan el
código y fallan el criterio (22-10: medidor sin `--libre`).

**Apartar modelos.**
- **Manual:** `lista_negra` en `catalogo.json`, cada modelo con su motivo medido. Hoy está vacía: los que había se
  retiraron del catálogo.
- **Automática:** el router aparta 12 h un modelo con 8 intentos o más y un 80 % de fallos o más en 24 h. Después le
  da un intento de prueba.

**Por qué falla un modelo:** `python "__MOTOR__\router\fallos.py"`
saca intentos, % de fallo, causa (429, corte de red, contexto), tiempo perdido y si está apartado.
Úsalo antes de culpar a la skill.

## Freebuff (desde el 22-10)

Freebuff es un agente de código gratis con anuncios y sin modo sin pantalla. El agente `freebuff`
(`~/.claude/agents/freebuff.md`) lo arranca oculto en una ConPTY con
`__MOTOR__\freebuff\fb.py`. No abre ventana, deja los anuncios
en su sitio sin leerlos y pasa a Claude solo el progreso del trabajo. Lo ves como cualquier otro agente.

- **`/free freebuff <tarea>`:** `Agent` con `subagent_type: "freebuff"` y la tarea entera de prompt.
  El hilo sigue planificando en Opus y corre el check al final, igual que con un constructor.
- **El agente siempre va por el router, nivel `rapido`**, también con el modo free apagado. Así lo
  pidió el usuario el 22-10: «hazlo siempre así para no usar la cuenta de Anthropic». Sin router no se
  lanza: dilo y sugiere `/modelos aqui`, sin pasarlo a Claude.
- **Modelo dentro de freebuff:** el mejor gratis que quepa en las horas del día, sin preguntar.
  Orden: GLM 5.3 Flash (4x) → DeepSeek V4.1 Flash (3x) → Glyph Cluster → MiMo v2.6 Flash Fast
  (2x) → Solar Pro 4 → Nemotron 3.5 Lightning → MiMo Flash Slow (1x). Sol, Argon y Gemini salen
  como «Paid plan» en la capa gratis. Hay 5 h al día; cada sesión es 1 h de reloj y `/end-session`
  devuelve las horas que no se gastaron.
- **Cuándo usarlo frente al router:** medido el 22-10 con 5 tareas difíciles por lado
  (`tests/comparacion_fb/resultados/c2/informe.md`). freebuff sacó 4/5 y el router gratis, nivel
  `codigo`, 3/5. Con n = 5 no se distingue. GLM-5.3 de NVIDIA no entró en la medida: daba 429. Regla:
  - Tarea difícil y quedan ≥ 4 h en freebuff (`fb.py estado`): freebuff, que entra con GLM 5.3 Flash.
  - Si no, el router.
  - Si los niveles del router dan 429, freebuff con lo que quepa (Glyph o Nemotron no gastan horas).
- **Ojo con el modo free y el 429:** si todos los modelos de un nivel fallan, Claude Code reintenta el
  agente con `claude-sonnet-5-5` en la cuenta del usuario (medido el 22-10: 18 peticiones).
  - Desde el 22-10 el router prueba antes hasta 3 modelos gratis sanos de otros niveles
    (`respaldo_libre` en `catalogo.json`).
  - Solo si esos también fallan cae a Sonnet. El agente `freebuff` nunca cae: el mod lo corta.
  - Para ver si hubo caída a Sonnet: `free.py informe` o el log del router; dilo en el informe.
- **Modelo colgado:** el router lo deja a los 200 s sin respuesta (`primer_byte_s`), no a los 300.
  Con 200 s cabe el 99 % de las respuestas buenas medidas.
- **Nada privado:** freebuff y sus modelos pueden usar los datos para entrenar. Mismas reglas que
  los gratis.

## Arreglar sin cerrar la sesión

Nunca hace falta cerrar Claude Code para aplicar un arreglo. Qué se recarga y cómo:

| Cambias | Se aplica | Cómo |
|---|---|---|
| `freebuff/fb.py`, los checks | al instante | cada llamada es un proceso nuevo |
| Agente `~/.claude/agents/freebuff.md` | al instante | el siguiente `Agent` lo lee (MEDIDO 23-10: pasó de 4 a 2 herramientas sin reiniciar) |
| Código de un mod (`~/.claude/mods/<mod>/hooks/`) | solo, al guardar | Claude Code lo recarga cuando la carpeta se calma; para forzarlo, `/reload-plugins` |
| Mod NUEVO | copiándolo a `__HOME__\.claude\dev-mods\<id de la sesión>\<mod>\` | MEDIDO 23-10: `/reload-plugins` NO coge un mod añadido a `CLAUDE_CODE_PLUGIN_DIRS` a mitad de sesión (esa lista se lee al arrancar). La carpeta `dev-mods` sí: el usuario contesta una vez «Activar» y carga al acabar el turno. Vale solo esta sesión; en las siguientes carga el de `CLAUDE_CODE_PLUGIN_DIRS`, y si se reanuda esta sesión hay que borrar la copia de `dev-mods` para que no choquen |
| Una skill | con `/reload-skills` | |
| `catalogo.json` (niveles, lista negra, config) | solo | el router lo relee |
| `router/router.py` | reiniciando solo el router | `claude_libre.py --detener` (solo ese PID) y `claude_libre.py --router`; la sesión sigue |

Fuente de los mods: `modelos-libres\mod\<mod>`; el instalado es una copia. **Primero comprueba**:
`python "__MOTOR__\freebuff\reparar.py"` (añade `--arreglar` para copiar los
mods, levantar el router y marcar los trabajos huérfanos; `--horas` para ver el saldo de freebuff).
Si el mod no carga tras guardar, el motor deja corriendo la versión anterior: arregla el error y `/reload-plugins`.

## Con otras skills

- **construir:** igual que siempre. Los checks los corre el hilo. Si una tarea falla dos veces con la
  misma firma por un constructor gratis, la tercera va con el modo apagado para ese agente (`modo_free`
  off, lanzar, `modo_free` on), o la hace el hilo si es S y ya está en contexto.
- **investigar:** carriles y abogado salen gratis. El abogado va por `razonar` y los carriles por
  `investigar`, que empiezan por modelos distintos.
- **misión:** el estratega va con `model: "opus"` (Fable solo con «usa fable») y sigue en Claude. Intérpretes, rastreadores,
  fiscal, probador y revisores salen gratis. El fiscal (`razonar`) y el constructor (`codigo`)
  empiezan por modelos distintos, así que quien construye no es quien escribe la prueba.
  `contrato aprobar` y `cerrar` no cambian.

## Regla larga: código largo o difícil

- **Código largo o difícil: dale un plazo.** El 19-10, en 3 de 4 encargos de código o de archivos largos los agentes gratis
  no escribieron nada; uno estuvo 57 min. Investigar y comprobar sí lo hicieron bien. Causa hallada el mismo día: el
  router estimaba 172k tokens por petición (contaba herramientas MCP que no manda; llegaban 41k) y a GLM-5.3 le dejaba
  unos 4k de salida, poco para escribir un archivo. Arreglado (`tests/check_c13_estimacion.py`); vuelve a medirlo. Si un constructor gratis lleva
  20 min sin cambiar ningún archivo (`git diff --stat` o `ls -la`), páralo con TaskStop y pasa a la regla de construir.
