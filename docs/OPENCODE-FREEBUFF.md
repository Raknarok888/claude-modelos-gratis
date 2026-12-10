# opencode y freebuff

opencode y freebuff son dos CLIs de código con planes gratis. Este sistema los maneja sin abrir ventanas: Claude les pasa un encargo, ellos trabajan en una carpeta y Claude lee un informe corto. Tu hilo principal no gasta créditos en el trabajo de código.

| | opencode | freebuff |
|---|---|---|
| Driver | `<motor>\opencode\oc.py` | `<motor>\freebuff\fb.py` |
| Cómo corre | `opencode run --format json`, oculto | en una terminal oculta (ConPTY), leyendo su pantalla |
| Datos del trabajo | `~/.opencode-mod/trabajos/<id>/` | `~/.freebuff/trabajos/<id>/` |
| Dependencias extra | ninguna | `pip install pywinpty pyte` |
| Coste | solo modelos de 0 $ | solo modelos a 0 horas de saldo |

`<motor>` es la carpeta donde el instalador puso el motor (por defecto `~/modelos-libres`).

## 1. Instalar los CLIs

```
npm i -g @opencode/cli
npm i -g freebuff
pip install pywinpty pyte
```

Si el paquete de opencode cambia de nombre, usa el que dé el comando `opencode`. Lo que importa es que `opencode` y `freebuff` queden en el PATH. Compruébalo:

```
opencode --version
freebuff --help
```

El instalador (`python instalar.py`) avisa al final de cuáles faltan en el PATH.

## 2. Primer inicio de sesión (a mano)

Cada CLI pide iniciar sesión la primera vez. Hazlo tú, en tu propia terminal, no desde Claude:

1. Abre una terminal normal.
2. Escribe `opencode`, completa el inicio de sesión y ciérralo.
3. Escribe `freebuff`, completa el inicio de sesión y ciérralo.

Los drivers no pueden iniciar sesión por ti. Si la sesión caduca, repite el paso.

freebuff se paga con anuncios de texto en su propia pantalla. Los drivers no los leen ni los copian. Su plan gratis puede guardar y usar lo que envías: nada privado.

## 3. Cómo los manejan los drivers

Los dos drivers tienen las mismas órdenes principales:

```
python <motor>\opencode\oc.py  hacer  --cwd DIR (--archivo F | --texto T) [--modelo auto|<id>] [--plazo-min 40] [--max-s 540]
python <motor>\opencode\oc.py  lanzar --cwd DIR (--archivo F | --texto T) [--modelo ...]    # imprime el id y vuelve
python <motor>\opencode\oc.py  esperar ID [--max-s 540]
python <motor>\opencode\oc.py  parar ID
python <motor>\opencode\oc.py  estado [ID]
python <motor>\opencode\oc.py  modelos                    # solo opencode: la cadena con su disponibilidad
python <motor>\opencode\oc.py  probar [--modelo X]        # solo opencode: prueba cada modelo

python <motor>\freebuff\fb.py  hacer  --cwd DIR (--archivo F | --texto T) [--modelo auto|"Nemotron 3.5 Lightning"] [--plazo-min 50] [--consola] [--max-s 540]
python <motor>\freebuff\fb.py  lanzar --cwd DIR ...
python <motor>\freebuff\fb.py  esperar ID [--max-s 540]
python <motor>\freebuff\fb.py  parar ID
python <motor>\freebuff\fb.py  estado [ID]                # sin ID: las horas que quedan
```

- `hacer` lanza y espera hasta `--max-s` segundos (540 por defecto). Si el trabajo sigue, acaba con `ESTADO: trabajando` y un `ID:`.
- `esperar ID` sigue esperando y muestra el progreso nuevo.
- `lanzar` solo arranca y devuelve el id.
- `parar ID` corta por PID exacto, nunca por nombre de proceso.

### El encargo

Es un texto o un archivo (`--archivo`; los textos de más de 6000 caracteres siempre van por archivo en opencode). Cuando lo mandan los agentes o el workflow, el encargo puede empezar por estas líneas:

```
Modelo: opencode/glm-5.3-flash-free
Plazo: 20
Carpeta de trabajo (cwd): C:\Users\<tu-usuario>\copias\mi-proyecto
Trabaja SOLO dentro de esa carpeta.
Encargo: añade la función suma(a, b) en suma.py y un test en test_suma.py.
```

- `Modelo:` fija el modelo. Sin la línea, o con `auto`, el driver elige el mejor gratis disponible y baja solo al siguiente si uno falla o llega a su cuota (también con modelo fijo).
- `Plazo:` son minutos (`--plazo-min`). Por defecto, 40 en opencode y 50 en freebuff.
- La carpeta de trabajo es el `--cwd`. El motor solo puede escribir dentro de ella.

### Reglas de seguridad de los drivers

- opencode: solo ids de 0 $ (acaban en `-free` o `:free`, `opencode/big-pickle`, una lista corta de Ollama Cloud gratis y las vías gratis del router). Cualquier otro se rechaza. Si un paso cobra, mata el trabajo (`ESTADO: error`, motivo `cobra`).
- opencode: no deja escribir fuera de la carpeta de trabajo (ni con redirecciones ni con `mkdir`). Un `python -c` sí podría: trabaja siempre en una copia.
- opencode: el hijo no carga tus skills ni tu configuración de Claude Code.
- freebuff: con `--consola` solo usa modelos a 0 h de saldo. Nunca confirma un cambio a Claude/Sonnet/Opus/Haiku.
- freebuff: no reenvíes el mismo encargo varias veces seguidas. freebuff da un «strike» por uso automatizado repetido y el driver no reintenta tras ese aviso.
- Ambos: `.free/` (donde los agentes dejan el encargo) se saca de git solo.

### El informe

Los agentes `opencode` y `freebuff` devuelven un informe de 15 líneas como mucho. Las dos primeras líneas son literales y las puede leer un script:

```
ESTADO: hecho
ID: <id del trabajo>
```

Valores de `ESTADO`: `hecho`, `trabajando`, `plazo` (se acabó el tiempo), `parado` (cayeron todos los modelos gratis o lo paraste), `error`. Después vienen: modelo usado, archivos que cambió, qué comprobó y qué quedó sin hacer.

Los archivos de cada trabajo están en su carpeta de datos: `estado.json`, `progreso.log` y `final.md`.

Ejemplo a mano, para una carpeta de prueba:

```
python "%USERPROFILE%\modelos-libres\opencode\oc.py" hacer --cwd "C:\Users\<tu-usuario>\copias\demo" --texto "Crea hola.py que imprima hola" --max-s 300
python "%USERPROFILE%\modelos-libres\opencode\oc.py" esperar <ID>
```

## 4. Comandos dentro de Claude Code

Los mods `opencode` y `freebuff` dan un comando cada uno. Abren una pestaña lateral con una conversación con ese motor.

| Escribes | Qué pasa |
|---|---|
| `/opencode` | abre la pestaña de opencode |
| `/opencode <tarea>` | manda la tarea a opencode en su pestaña |
| `/opencode on [modelo]` | encendido: cada agente `constructor` lo hace opencode (con `modelo`, fija ese; debe ser de 0 $) |
| `/opencode auto` | automático: cada agente de código lo hace el más potente entre el mejor modelo del router y el mejor de opencode |
| `/opencode off` | apagado: los agentes salen como siempre |
| `/opencode estado` | modo, mejor modelo disponible y cuántos agentes se mandaron en esta sesión |
| `/opencode probar` | prueba los modelos gratis en segundo plano; mira `/opencode estado` después |
| `/opencode nuevo` | conversación nueva |
| `/opencode cd <ruta>` | cambia la carpeta de trabajo de la pestaña |
| `/opencode modelo <nombre>` | cambia el modelo de la pestaña |
| `/opencode cerrar` | cierra la pestaña |

`/freebuff` es igual, con `on [modelo]`, `off`, `auto`, `estado`, `nuevo`, `cerrar`, `cd <ruta>` y `modelo <nombre>` (el nombre es el de freebuff, por ejemplo `Nemotron`). No tiene `probar`; para ver las horas que quedan usa `/freebuff estado` o la tecla `h` del panel `/modelos`.

En la pestaña, `Esc` te devuelve al chat. El modo (`on`, `auto`, `off`) se guarda en `~/.opencode-mod/modo.json` y `~/.freebuff/modo.json`, y el panel `/modelos` lo lee.

Además, cada mod registra una herramienta para Claude (`opencode_resultado` y `freebuff_resultado`) que devuelve lo que hizo el motor en los últimos mensajes. Claude la usa para contarte qué pasó sin relanzar el trabajo.

Los encargos por estos comandos y por los agentes solo salen por el router: si la sesión no pasa por él, el mod rechaza el agente. Arreglo: `/modelos aqui` (ver `docs/PANEL.md`).

## 5. Los agentes `opencode` y `freebuff`

Son subagentes de Claude Code (`~/.claude/agents/opencode.md` y `freebuff.md`). No escriben código. Hacen tres cosas:

1. Escriben el encargo tal cual en `<cwd>/.free/<motor>-<hora>.md` (sustituyendo cualquier secreto por `[OMITIDO]`).
2. Lanzan `oc.py hacer` o `fb.py hacer` (una sola vez) y siguen con `esperar` mientras el estado sea `trabajando`.
3. Devuelven el informe de la sección anterior.

El mod `modelos` los manda siempre por un modelo gratis rápido del router (`libre/rapido`), aunque el modo free esté apagado. Se usan con la herramienta Agent (`subagent_type: "opencode"` o `"freebuff"`), o con `/free freebuff <tarea>`.

Reglas de los agentes: solo modelos de la lista blanca, nunca matan procesos por nombre, no hacen commit, no tocan `.env`, y si el motor falla informan, no lo repiten a mano.

## 6. `/freegrupo`: varias tareas a la vez

Para repartir N tareas independientes. Claude solo las escribe y lee un resumen de 10 líneas; el programa `freegrupo.py` hace el resto con modelos gratis, sin ningún agente de Claude.

Cada tarea debe traer un check que falle hoy y pase al acabar (por ejemplo `python -m pytest -q`). Sin check, la tarea sale «sin verificar».

```
python "%USERPROFILE%\.claude\skills\freegrupo\scripts\freegrupo.py" correr --cwd C:\copias\mi-proyecto --check "python -m pytest -q" --tarea "implementa suma en suma.py" --tarea "implementa resta en resta.py"
python "%USERPROFILE%\.claude\skills\freegrupo\scripts\freegrupo.py" estado [run]
python "%USERPROFILE%\.claude\skills\freegrupo\scripts\freegrupo.py" aplicar <run> <id>
```

Opciones de `correr`: `--tareas tareas.json` (en vez de `--tarea`), `--motor opencode|freebuff|alterno` (por defecto `alterno`), `--vueltas 2` (intentos por tarea), `--plazo-min 20`, `--revisor libre/razonar`.

Cómo trabaja:

- Copia la carpeta a `~/.freegrupo/runs/<run>/<id>/copia` (sin `.git`, `.env*`, claves, `*.pem` ni `node_modules`). El original no se toca hasta `aplicar`.
- Corre hasta 3 sesiones de opencode y 1 de freebuff a la vez.
- Corre el check, y un modelo gratis revisa el diff.
- Si falla, reintenta con el otro motor y le pasa los problemas.
- Resultado por tarea: `cumple`, `sin_verificar`, `para_claude` o `rechazada`.
- `aplicar <run> <id>` copia lo que cumple a la carpeta original. Corre después el check ahí.

## 7. El workflow `motores-gratis`

Para una tanda de encargos de código acotados. Se lanza desde Claude Code con la herramienta Workflow:

```
Workflow({ scriptPath: '<tu-home>\\.claude\\workflows\\motores-gratis.js', args })
```

(También vale `name: 'motores-gratis'`; si la carpeta `workflows` es nueva, el nombre puede tardar unos minutos en registrarse. Mientras, usa `scriptPath`.)

Argumentos de `args`:

| Argumento | Qué es |
|---|---|
| `cwd` | obligatorio, global o por tarea. Una **copia** del proyecto, nunca una ruta instalada de `~/.claude` |
| `tareas` | lista de textos, o de objetos `{encargo, cwd, motor, modelo, check}` |
| `motor` | `opencode` (por defecto), `freebuff` o `alterno` (los alterna por tarea) |
| `modelos` | `{opencode, freebuff}`: modelo fijo por motor |
| `check` | comando de aceptación, por ejemplo `python -m pytest -q`. Sin él, el revisor lo detecta: pytest si hay tests, `npm test` si hay `package.json`, si no compila los `.py` |
| `inicio` | salida de `date '+%F %T'` justo antes de lanzar. La guardia de `~/.claude` mira desde esa hora (sin ella, 90 min) |
| `plazo_min` | minutos por motor (15 por defecto, máximo 45) |
| `revisar` | `false`: todo gratis, sin revisión ni escalera |
| `reintentar` | `false`: no probar el otro gratis si falla el primero |
| `escalar` | `false`: no llamar a Sonnet si fallan los dos gratis |

Ejemplos de `args`:

```
{ cwd: 'C:\\Users\\<tu-usuario>\\copias\\mi-proyecto',
  tareas: ['añade suma() en suma.py con su test', 'añade resta() en resta.py con su test'],
  motor: 'alterno',
  check: 'python -m pytest -q' }
```

```
{ tareas: [
    { encargo: 'arregla el bug de parse_fecha', cwd: 'C:\\copias\\a', motor: 'freebuff', modelo: 'GLM', check: 'python -m pytest -q' },
    { encargo: 'añade el flag --json', cwd: 'C:\\copias\\b', motor: 'opencode' } ] }
```

Escalera por tarea: el motor gratis, luego una revisión barata con Haiku (un solo comando: diff y check). Si no cumple, el otro motor gratis con los problemas que vio Haiku; si tampoco, Sonnet; y Haiku vuelve a comprobar. Un motor que acaba en `plazo`, `parado` o `error` cuenta como fallo.

Qué hace además:

- Las tareas de una misma carpeta van en serie. Las de carpetas distintas, en paralelo.
- Rechaza carpetas que sean tu home, la raíz de tus proyectos, o estén dentro o por encima de `~/.claude`, `~/.modelos-libres`, `~/.mis-claves` o `~/.ssh`.
- Rechaza encargos que mencionen `.env`, `claves.json`, credenciales, api key, contraseñas o secretos.
- Devuelve un `resumen` (cumplen, resueltas gratis, resueltas por Sonnet, sin resolver, agentes de Claude) y, por tarea, `cumple`, `resuelto`, `evidencia` e `intentos`.

Cuándo conviene: tareas acotadas, con check y sin prisa. Si los dos gratis fallan, la escalera cuesta más que usar Sonnet directo; para trabajo con prisa o de criterio, usa un agente Sonnet normal.

## 8. Reparar sin cerrar Claude Code

```
python <motor>\freebuff\reparar.py              # diagnostica; cada línea dice OK o FALLA con el paso exacto
python <motor>\freebuff\reparar.py --arreglar   # copia los mods, levanta el router, marca trabajos huérfanos
python <motor>\freebuff\reparar.py --horas      # saldo de horas de freebuff
```
