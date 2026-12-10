# El panel `/modelos`

Con el mod `modelos` instalado, `/modelos` abre un panel en el lado derecho de Claude Code. Muestra por dónde va tu sesión, qué modelo gratis hace cada nivel de dificultad y las listas de modelos por categoría. Si la terminal es estrecha, el panel aparece al ensancharla.

`Esc` te devuelve al chat. `/modelos cerrar` lo cierra.

## Qué muestra

1. **Arriba**: cómo sale esta sesión (gratis por el router, o directa a Anthropic) y el «modo general» del router, con el paso automático.
2. **Quién hace qué**: para cada nivel de dificultad, qué modelo lo atiende, el orden en que se usarían los demás y, si alguno está en pausa, por qué y hasta cuándo.
3. **Caja «Código»**: los modelos del router y de freebuff/opencode juntos en una lista por nota, con «Ahora iría a: …» y las horas que quedan de freebuff.
4. **Listas por categoría** (tecla `v`): los modelos de mejor a peor en cada categoría, con cuáles son gratis hoy.

Si el router no está en marcha, el panel lo dice y ofrece arrancarlo.

## Niveles

Claude Code pide `opus`, `sonnet` o `haiku` según la tarea. El router los convierte en tres niveles de modelos gratis:

| Claude Code pide | Nivel en el panel | Id del nivel |
|---|---|---|
| `opus`, `fable` | Difícil | `dificil` |
| `sonnet` | Medio | `medio` |
| `haiku` | Fácil | `rapido` |

Cada nivel es una lista ordenada. Si el primer modelo falla o llega a su límite, el router pasa solo al siguiente, que suele ser de otro proveedor para que no caigan a la vez. Puedes pedir uno a mano con `libre/<nivel>` o `libre/<modelo>`.

El **modo free** (ver abajo) usa cinco niveles más finos para repartir los subagentes:

| Nivel | Para qué |
|---|---|
| `codigo` | agentes que escriben código (`constructor`) |
| `razonar` | revisar, probar, criticar, planificar (`revisor`, `probador`, `fiscal`, `abogado`, `interprete`) |
| `investigar` | buscar y leer (`investigador`) |
| `medio` | `Explore` y el resto |
| `rapido` | tareas mecánicas y los agentes `opencode` y `freebuff` |

El hilo principal, `Plan` y los agentes con `model: "fable"` se quedan en Claude.

## Teclas

| Tecla | Qué hace |
|---|---|
| `l` | modo general libre: las sesiones híbridas van a modelos gratis |
| `a` | modo general Anthropic. Si el router está parado, `a` lo arranca |
| `p` | activa o desactiva el paso automático a modo libre cuando Anthropic dice que no quedan créditos |
| `1`, `2`, `3` | elige el nivel (Difícil, Medio, Fácil) |
| `v` | alterna entre «niveles» y «listas por categoría» |
| `r` | actualiza (o reintenta si el router no responde) |
| `w` | abre el panel web en el navegador |
| `f` | en la caja «Código»: cambia freebuff entre apagado, automático y siempre |
| `k` | en la caja «Código»: lo mismo para opencode |
| `h` | mira las horas que quedan en freebuff |
| `o` | cambia el orden de los modelos: por potencia o por fiabilidad medida |
| `Esc` | vuelve al chat |

En la vista de listas, cada categoría tiene su tecla (`1` a `9`, después `b`, `c`, `d`, `e`, `g`; algunas pueden coincidir con las de arriba según la vista, y siempre puedes hacer clic).

### Fijar un modelo

Pulsa un modelo de la lista de un nivel: pasa a ser el primero de ese nivel. Púlsalo otra vez y lo sueltas. En la caja «Código», fijar un modelo de freebuff manda siempre a freebuff con él; soltarlo vuelve a automático.

Lo mismo con comandos:

```
/modelos fijar <nivel> <modelo>     # nivel: dificil, medio o rapido (también «difícil», «fácil»)
/modelos soltar <nivel>
```

## Listas por categoría

Con `v` ves los modelos ordenados de mejor a peor en cada categoría, con la fuente de cada nota y cuáles puede usar el router hoy:

`codigo-agentes`, `herramientas`, `razonamiento`, `conocimiento-general`, `contexto-largo`, `clase-opus`, `espanol`, `escritura`, `vision`, `velocidad`, `precio-valor` y `gratis-hoy`.

Los datos están en `<motor>/listas/` (un `.md` por categoría y `categorias.json`). Ver `motor/listas/README.md`. Los modelos gratis son más flojos que Claude: las listas dicen cuánto.

## Comandos `/modelos`

| Comando | Qué hace |
|---|---|
| `/modelos` | abre el panel |
| `/modelos estado` | resumen en texto: modo, niveles y qué modelo atiende cada uno |
| `/modelos libre` / `/modelos anthropic` | modo general del router |
| `/modelos auto on` / `auto off` | paso automático a libre si se acaban los créditos |
| `/modelos fijar <nivel> <modelo>` / `soltar <nivel>` | fija o suelta el primer modelo de un nivel |
| `/modelos orden potencia` / `fiable` / `estado` | orden de los niveles: por nota publicada, o por aciertos medidos |
| `/modelos free on` / `off` / `estado` | modo free (ver abajo) |
| `/modelos aqui` | hace que esta sesión pase por el router, para que los subagentes de buscar y leer salgan gratis. Lo recuerda para las sesiones siguientes |
| `/modelos directo` | devuelve esta sesión a tu cuenta de Claude |
| `/modelos arrancar` | arranca el router |
| `/modelos cerrar` | cierra el panel |

`/modelos aqui` hace falta para los agentes `opencode` y `freebuff`, para `/freegrupo` y para el workflow: sin router, el mod los rechaza. Una sesión abierta con `claude-libre` ya va por el router desde el principio. Si la sesión usa otra pasarela (`ANTHROPIC_BASE_URL`), el mod no la toca.

## Panel web

`http://127.0.0.1:8795/_libre/` (también `claude-libre --panel` o la tecla `w`). Es el mismo estado del router en el navegador. Solo escucha en tu propio PC.

## Herramientas que el mod da a Claude

El mod `modelos` registra tres herramientas (aparecen como `mcp__modelos__...`):

| Herramienta | Qué hace |
|---|---|
| `consultar` | manda un texto a un modelo gratis (`nivel`: `dificil`, `medio` por defecto o `rapido`; o `modelo`: alias del catálogo) y devuelve su respuesta. Sin herramientas. Campos opcionales: `sistema`, `max_tokens` |
| `agente_libre` | lanza una sesión completa de `claude-libre` y devuelve su resultado. Por defecto solo lee y busca (`permisos: lectura`). Con `permisos: edicion` también escribe y ejecuta comandos **sin pedirte permiso**: solo para tareas acotadas y carpetas de prueba. Campos: `nivel`, `carpeta`, `max_turnos` (12 por defecto, tope 40). Corta a los 10 minutos |
| `modo_free` | `accion`: `on`, `off` o `estado`; `ambito`: `tarea` (por defecto, caduca a las 4 h) o `sesion`. Con el modo encendido, casi todos los subagentes salen por modelos gratis según su tarea |

`/free on`, `/free off` y `/free estado` (la skill `free`) llaman a `modo_free`.
