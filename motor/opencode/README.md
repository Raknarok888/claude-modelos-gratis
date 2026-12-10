# opencode/oc.py — opencode como agente de código, sin ventana

opencode (probado con 1.19.5) tiene `run --format json` (un evento JSON por línea), así que no hace falta ConPTY. `oc.py` lanza
`opencode run` oculto desde un servidor separado (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`),
lee los eventos y deja todo en `~/.opencode-mod/trabajos/<id>/` (`OC_HOME` lo cambia). Contrato común: `CONTRATO.md`.
Sin dependencias (solo stdlib).

```
python oc.py hacer  --cwd DIR (--archivo F | --texto T) [--modelo auto|<id>] [--plazo-min 40] [--max-s 540]
python oc.py lanzar --cwd DIR (--archivo F | --texto T) [--modelo auto|<id>] [--plazo-min 40]   # imprime el id
python oc.py esperar ID [--max-s 540]     # progreso nuevo + «ESTADO: trabajando|hecho|plazo|parado|error»
python oc.py parar ID                     # orden de parar; si no cierra en 20 s, taskkill del árbol del servidor
python oc.py estado [ID]                  # JSON del trabajo; sin ID: modo, modelos con disponibilidad, últimos 5
python oc.py probar [--modelo X ...] [--fondo]   # «responde solo OK» por modelo, silencio máx 45 s
python oc.py modelos                      # la cadena automática con su disponibilidad
```

## Reglas

- **Dinero**: solo ids de 0 $ (`-free`, `:free`, `opencode/big-pickle`, `OLLAMA_GRATIS`, `PROPIOS`). Fuera de la lista =
  `SystemExit`, nunca se ejecuta. Un `step_finish` con `cost > 0` mata el intento, `ESTADO: error` motivo `cobra`, y no
  se prueba otro modelo. `nvidia/`, `google/`, `openrouter/`, `ollama` siguen permitidos **a mano** (`--modelo`), nunca
  en la cadena automática.
- **Cadena automática** (`auto`): solo los modelos free de opencode (`opencode/*-free` y `opencode/big-pickle`), leídos de
  `opencode models opencode` con caché de 1 h en `OC_HOME/modelos_free.json`; si falla, los 8 internos. Orden:
  glm-5.3-flash-free, deepseek-v4.1-flash-free, big-pickle, mimo-v2.6-flash-free, nemotron-3.5-super-vl-free,
  nemotron-3.5-lightning-free, flint-40b-free, beam-free; un `-free` nuevo va al final y uno que desaparezca sale solo.
  Salta los que `disponibles.json` marca `ok:false` hace menos de `OC_ENFRIAR_H` (3 h; cuota y «no disponible», solo
  `OC_ENFRIAR_CUOTA_MIN` = 10 min). `--modelo <id>` fijo: si falla, `error` (con `--consola` sigue la cadena).
- **Límite / 429 / saturación a media tarea**: espera lo que diga el aviso («Please retry in 44s», `Retry-After`; tope 120 s,
  sin cifra 20 s), con una línea de cuenta atrás cada 10 s en `progreso.log`, reintenta el MISMO modelo con la MISMA
  sesión (`--session`, mensaje «Sigue con la tarea donde la dejaste») y si vuelve a fallar pasa al siguiente free con la
  misma sesión. Límite mensual / «Free usage limit reached» no se espera. Tope de espera total por trabajo:
  `OC_ESPERA_TOTAL_S` (300). Modelo retirado (410, «not found», «unavailable»): siguiente al momento y fuera de la cadena hasta que el refresco de
  `opencode models` lo vuelva a listar Y pasen 24 h (la cuota sigue con su enfriado de 10 min). «This API key has
  expired»: motivo `clave caducada`, línea clara en el progreso y siguiente.
- **Todos los free caen**: estado `parado`, `sin_modelo: true`, `aviso` de una línea en `estado.json`, y `final.md` con
  ese aviso + los últimos textos del modelo + archivos cambiados. Nunca «hecho» sin texto final.
- **Permisos (1.19.5)**: `OPENCODE_CONFIG_CONTENT` con `"*":"allow"` primero (nada en `ask`, que en `run` puede colgar),
  `external_directory` y `doom_loop` en deny, `edit` deny salvo `**/<últimas 3 carpetas del cwd>/**` (vale con espacios y
  ñ) y `bash` sin rm/del/git destructivo/taskkill. Causa del «no deja escribir dentro» medido el 28-10: opencode 1.19.5
  toma la carpeta de la variable **PWD**, y Git Bash la deja con otra carpeta; `env_hijo` pone `PWD` = la carpeta del
  trabajo. Escribir fuera se bloquea (`paso N · write … · bloqueado: fuera de la carpeta`). Bash puede seguir escribiendo
  donde quiera: se trabaja en copias.
- **El hijo no carga nada de Claude Code** (`OPENCODE_DISABLE_CLAUDE_CODE`, `_SKILLS`, `_PROMPT` y
  `OPENCODE_DISABLE_EXTERNAL_SKILLS` = 1): medido el 28-10, sin ellos un modelo cargó la skill `investigar` del usuario; con
  ellos responde «Skill "investigar" not found» (solo ve la `customize-opencode` de opencode).
- **bash fuera de la carpeta**: en 1.19.5 `external_directory: deny` cubre `cp` pero NO `>`/`>>` ni `mkdir`; se añaden
  reglas `BASH_FUERA` (redirecciones y mkdir/touch/cp/mv/tee/ln… hacia `/`, `X:`, `~`, `$`, `..`). Medido: `echo > ruta
  absoluta`, `mkdir` y `cp` fuera salen «bloqueado: comando no permitido»; `echo > dentro.txt` pasa. Un `python -c` puede
  seguir escribiendo fuera: se trabaja en copias.
- **Lo simulado nunca persiste**: `simular.json` no escribe en `disponibles.json` (ni enfría ni retira modelos reales).
- Si todos caen, `final.md` lista «Pasos hechos» (con herramienta y objetivo), «Último texto del modelo», «Archivos leídos»
  y «Archivos cambiados».
- Encargo > 6000 caracteres o `--archivo`: se pasa con `-f` y un mensaje corto.
- Binario: `OC_BIN` (ruta, o JSON con lista de argv), si no el `opencode.exe` de npm, si no `opencode` del PATH.
- Sin `small_model` opencode pide el título a un modelo de pago: `--title` y `small_model` = el mismo free.

## Salida de un trabajo

`progreso.log` (cada línea con `HH:MM:SS`):

- `modelo: X` (con `--consola`; sin ella `[oc] modelo: X`)
- `paso N · <herramienta> <objetivo corto> · <s> s` (un paso sin herramienta: `paso N · respuesta · <s> s`), y al final ` · bloqueado: fuera de la carpeta` /
  ` · bloqueado: comando no permitido` / ` · error: <motivo corto>` cuando toca
- `<modelo> dio cuota: espero 44 s y sigo con la misma conversación`
- `esperando: <modelo> pidió esperar 44 s por cuota · quedan 30 s` (también «por saturación»; cada 10 s)
- `reintento: <modelo> tras esperar 44 s`
- `clave caducada: <modelo> (…); sigo con otro modelo`
- `sin modelo gratis: <modelo>: <motivo>; …` (una línea)
- última: `terminó en 42 s` / `1 min 42 s` / `1 h 2 min` (mismo formato en las esperas y cuentas atrás)

`estado.json`: lo de siempre (id, estado, fase, cwd, modelo, descartados, tokens, coste, pasos, inicio, fin, sesion, aviso…) y
nuevos: `segundos` (duración total, viva), `espera_cuota_s` (suma de segundos esperados por cuota), `cadena` (modelos de
la cadena de ese trabajo, en orden), `espera` (`{modelo, segundos, motivo, hasta}` mientras cuenta atrás, si no `null`),
`sin_modelo` (true si cayeron todos). `final.md`: texto final + `---` + resumen.

## Fallos provocados (solo pruebas)

Si existe `simular.json` en la carpeta de trabajos (`OC_HOME/trabajos`, por defecto `~/.opencode-mod/trabajos`, o
`CONSOLA_OC_TRABAJOS`), el servidor lo lee en cada intento y simula **sin llamar al modelo** para ese intento. Va por
archivo porque oc.py puede lanzarse por WMI (`Win32_Process.Create`), que no hereda el entorno:

```
{"cuota": "glm-5.3-flash-free", "espera_s": 5}   el primer intento de ese modelo da 429 «Please retry in 5s»
{"retirado": "glm-5.3-flash-free"}               ese modelo da 410 (retirado)
{"todos": true, "espera_s": 3}                   todos los free dan cuota
{"todos": true, "tras_pasos": 3}                 el primer modelo trabaja DE VERDAD 3 pasos y desde ahí todo da cuota
                                                 (reintentos incluidos): hay sesión real y «lo que llevaba hecho» real
```

Borra el archivo al terminar.

## Pruebas

`python tests/check_oc_driver.py` (opencode falso `tests/fake_opencode.py`: modos `FAKE_OC_MODO` ok, error402, silencio,
cuota_log, cuota_una, retirado, clave, coste, lento; `FAKE_OC_MODOS="id=modo,..."` por modelo; `FAKE_OC_MODELOS` para
`opencode models`). Imprime `COMPROBADOS n`. Ganchos de prueba de la lista: `OC_MODELOS_FREE` y `MODELOS_LIBRES_POTENCIA`.
