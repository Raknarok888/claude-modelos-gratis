---
name: free
description: "Usar cuando el usuario escriba /free <tarea>, /free on, /free off o /free estado, o diga «usa los free», «con modelos gratis», «sin gastar créditos», «que lo haga un modelo gratis», o pida un workflow con freebuff u opencode («lanza un workflow con los gratis», «usa freebuff y opencode en el workflow»). Se combina con la skill de la tarea. No usar para precios de modelos."
---


# Free

el usuario quiere que el trabajo pesado (leer, buscar, programar, revisar) no gaste créditos de Claude. El
parámetro `model` de la herramienta Agent es una lista cerrada (sonnet, opus, haiku, fable), así que
una skill sola no puede mandar un agente a otro modelo. Lo hace el mod `modelos`: con el **modo free**
encendido, reescribe cada subagente a un nivel del router local (127.0.0.1:8795), que lo sirve con un
modelo gratis y pasa al siguiente si uno se agota. Esta skill decide quién planifica, enciende el modo,
deja que la tarea siga su skill normal y al final cuenta cuánto salió gratis.

Herramienta: `mcp__modelos__modo_free` con `accion` on, off o estado (`ambito` tarea o sesion).
Script: `python __HOME__\.claude\skills\free\scripts\free.py` (abajo `free.py`).
Lista de modelos por tarea y su porqué: `references/modelos.md`.

## Órdenes

| el usuario escribe | Qué haces |
|---|---|
| `/free <tarea>` | el flujo de abajo |
| `/free on` | `modo_free` on, ambito sesion; responde con lo que devuelve |
| `/free off` | `modo_free` off; responde con el reparto que devuelve |
| `/free estado` | `modo_free` estado |
| `/free freebuff <tarea>` | la tarea de código va al agente `freebuff` (abajo) |
| `/freebuff on/off/estado/auto`, `/modelos orden …`, panel `/modelos` | filas completas en `references/operacion.md` (antes de tocar freebuff o el orden del router, léelo) |
| «workflow con freebuff/opencode», «con los gratis» + ultracode | sección «En un Workflow» (abajo) |

## En un Workflow

`opencode` y `freebuff` valen como `agent()` de un Workflow: `agent(encargo, {agentType: 'opencode'})` o
`{agentType: 'freebuff'}`. El evento `agent.spawn` también salta para los `agent()` de Workflow, así que el mod
modelos los manda por libre/rapido igual que con la herramienta Agent. El código lo hace el motor real con su
modelo gratis. Medido el 09-11 en una carpeta de prueba: opencode (glm-5.3-flash-free) y freebuff (Solar Pro 4)
escribieron cada uno un test que pasa en 44 s. Los lectores hicieron 31 peticiones `libre/rapido` y 0 a Claude.

- **Tanda de encargos de código:** workflow guardado
  `Workflow({scriptPath: '__HOME__\\.claude\\workflows\\motores-gratis.js', args})`.
  Argumentos de `args`:
  - `cwd`: obligatorio, global o por tarea. Una **copia** del proyecto, nunca la ruta instalada.
  - `tareas`: textos u objetos `{encargo, cwd, motor, modelo, check}`.
  - `motor`: `opencode`, `freebuff` o `alterno`.
  - `modelos`: `{opencode, freebuff}`.
  - `check`: el comando de aceptación (p. ej. `python -m pytest -q`). Sin él, el revisor lo detecta solo:
    pytest si hay tests, `npm test` si hay `package.json`, si no compila los `.py`.
  - `inicio`: salida de `date '+%F %T'` justo antes de lanzar. La guardia de `~/.claude` mira desde ahí; sin ella, 90 min.
  - `plazo_min`: minutos por motor (por defecto 15, máximo 45).
  - `reintentar`: `false` para no probar el otro gratis cuando falla el primero.
  - `escalar`: `false` para no llamar a Sonnet cuando fallan los dos gratis.
  - `revisar`: `false` para que todo salga gratis (sin revisión ni escalera; 1 Haiku al final para la guardia).

  Escalera por tarea: motor gratis → Haiku → (no cumple) el otro gratis, con los problemas que vio Haiku →
  Haiku → (no cumple) Sonnet (`agentType: 'claude'`) → Haiku. Coste en Claude: 1 Haiku si acierta el primero,
  2 si acierta el segundo, 3 Haiku + 1 Sonnet si fallan los dos. Devuelve `resumen` (cumplen, resueltas gratis,
  resueltas por Sonnet, sin resolver, agentes de Claude) y por tarea `cumple`, `resuelto`, `evidencia` e `intentos`.

  Qué más hace el workflow:
  - Rechaza `__HOME__`, la raíz de `proyectos`, cualquier carpeta bajo o encima de `~/.claude`,
    `~/.modelos-libres`, `~/.ssh`, rutas con comillas o `$`, y cualquier carpeta con «privado» en el nombre.
  - Rechaza encargos que mencionen `.env`, `claves.json`, credenciales, api key, contraseñas o secretos.
  - Corre en serie las tareas de una misma carpeta y en paralelo las de carpetas distintas.
  - El revisor hace UNA sola llamada Bash ya armada en el script: crea repo si falta, `git add -N` para que los
    archivos nuevos salgan en el diff (sin `.env*`, `*claves*`, `*.pem`, `*.key`), check con `timeout 280`, guardia.
  - Un motor que acaba en `ESTADO: plazo/parado/error` cuenta como fallo y sube la escalera.
  - Cada agente parte de unos 30k tokens fijos leídos de la caché. Lo que se ahorra es el número de llamadas y de
    agentes. Medido el 09-11: cada revisor hizo 2 peticiones.
  - El hilo verifica al final con el check (la regla «el agente no es evidencia» sigue).

  **Cuándo conviene** (medido el 10-11, una tarea de 18 tests, n=1):
  - Gratis + Haiku: 86k tokens de agentes en 86 s. De esos, unos 46k fueron del lector, por el router gratis.
    Unos 40k fueron de Haiku (calculado por resta).
  - Sonnet directo: 68k tokens de Sonnet, en 19 s y 3 llamadas.

  Gratis + Haiku solo ahorra si el primer gratis acierta y lo que se busca es precio, no tiempo. Si fallan los dos
  gratis, la escalera cuesta 3 Haiku + 1 Sonnet: más que Sonnet directo. Regla: tarea acotada con check y sin prisa →
  `motores-gratis`. Con prisa, criterio, varios archivos o una tarea en la que los gratis ya fallaron → Sonnet directo
  (`agentType: 'claude'`, `model: 'sonnet'`).

  También se llama por nombre: `Workflow({name: 'motores-gratis', args})`. Si la carpeta `~/.claude/workflows` es
  nueva, el nombre tarda en registrarse: el 09-11 tardó unos minutos dentro de la sesión. Mientras tanto vale `scriptPath`.
- **Script propio**, por ejemplo uno que mezcle lectores gratis y un juez:
  - El encargo lleva `Carpeta de trabajo (cwd): <ruta>`. Sin esa línea trabajan en el cwd de la sesión (`__HOME__`).
  - Una misma carpeta va en serie: `fb.py --consola` pone candado de carpeta, y dos motores pisan los mismos archivos.
  - Modelo concreto: primera línea `Modelo: <id>`. En opencode, ids de su lista blanca. En freebuff, el nombre (GLM, Nemotron…).
  - Plazo: línea `Plazo: <min>` (pasa `--plazo-min`; sin ella, 40 min opencode y 50 freebuff).
  - El informe de los dos empieza con `ESTADO: …` e `ID: …` literales: léelos con una regex.
  - Sin `schema` en estos dos: su lector va en un modelo gratis rápido y devuelven texto.
  - El juez o el revisor va con `model: 'sonnet'`, nunca `fable`. Ese agente corre el check.
  - Sin router, el mod rechaza el agente y el `agent()` lanza un error. Arreglo: `/modelos aqui`.

## Flujo de `/free <tarea>`

1. **El plan lo haces tú en el hilo, corto.** Siempre, también si la tarea es grande. Si hay que
   leer código o archivos para planificar, un `Explore`, que sale gratis. En el hilo, 5 lecturas como
   mucho: cada petición del hilo reenvía toda la conversación.
2. **Encender:** `modo_free` on, ambito tarea. Si avisa de que la sesión no pasa por el router, dilo en
   una línea (`/modelos aqui` lo arregla) y sigue: los agentes irán por Claude.
3. **Hacer la tarea** con la skill que toque según tu `CLAUDE.md` o tus skills, como si el usuario
   la hubiera escrito sin `/free`. Si empieza por el nombre de otra skill, invoca esa skill con el resto del texto. Los agentes se lanzan como diga esa skill; el mod los reparte solo.
4. **Contar:** apunta la hora de inicio al empezar (HH:MM). Al acabar, `modo_free` estado y
   `free.py informe --desde HH:MM`.
5. **Apagar:** `modo_free` off.
6. **Informe al usuario:** conclusión primero; una línea «Gratis: n de m peticiones de agentes (sobre todo
   <modelo>)»; lo que hizo Claude y por qué; una sola acción siguiente.

## Quién va con qué en modo free

| Agente (si tienes agentes con estos nombres) | Nivel |
|---|---|
| `constructor`, o tarea de código | `codigo` |
| `investigador`, o tarea de investigar | `investigar` |
| `revisor`, `probador`, `fiscal`, `abogado`, `interprete`, o tarea de pensar | `razonar` |
| tarea mecánica (localizar, listar, contar) | `rapido` |
| `freebuff` (siempre, aunque el modo esté apagado) | `rapido` |
| `Explore` y el resto | `medio` |
| el hilo, `Plan`, `fork`, y todo agente con `model: "fable"` | Claude |

**Modelos que quedan, orden, apartar modelos, por qué falla un modelo, Freebuff y arreglar sin cerrar la sesión:** antes de elegir modelo, tocar el orden, usar `/free freebuff` o recargar un mod, lee `references/operacion.md` (lista de modelos fechada en `references/modelos.md`). OpenRouter se retiró el 26-10. Sin router no se lanza freebuff: dilo y sugiere `/modelos aqui`.

Lo que pide criterio (qué medir, cómo juzgar un resultado) y lo privado se quedan en Claude: los gratis aciertan el código y fallan el criterio.

## Receta: caída a Sonnet

Si `free.py informe` muestra caída a Sonnet, apagar el modo free (`/free off`) y avisar al usuario en una línea.

## Con otras skills

Las demás skills salen igual que siempre (los checks los corre el hilo). Reparto completo y qué hacer si un constructor gratis falla dos veces: `references/operacion.md#con-otras-skills`.


## Imágenes y vídeo con los gratis

Medido el 23-11 (lista viva en `modelos-libres/listas/vision_medido.md`). Ven imágenes: `google/gemini-3.5-flash-lite`,
`opencode/hy4-flash-free`, `opencode/mimo-v2.6-flash-free`, `opencode/deepseek-v4.1-flash-free` y
`opencode/nemotron-3.5-super-vl-free`. Vídeo nativo, ninguno: va por fotogramas con esos mismos cinco.

- Analizar un archivo: `python "__MOTOR__/opencode/medir_vision.py" ver --archivo RUTA --pregunta "..."`
  (`--modelo auto` elige el primero que ve ese medio y baja si falla; `--fotogramas 12` para vídeo).
- Repetir la medición cuando cambie la lista de modelos: `medir --paralelo 1` (unos 9 min).
- Nada privado en la imagen o el vídeo. Freebuff no ve archivos: su driver solo teclea texto.

## Reglas

- **Nada privado a los gratis.** NVIDIA y Google usan lo que reciben para mejorar sus modelos. No
  mandes claves, `.env`, `claves.json`, datos de cuentas, correo ni credenciales. Si una parte de la
  tarea lo toca, apaga el modo para ese agente y vuelve a encenderlo después.
- **Lo que dice un agente gratis no es evidencia.** El hilo corre el check o lee el archivo antes de
  dar algo por hecho.
- **Son lentos.** GLM-5.3 tarda unos 30 s por petición (medido el 19-10). Lanza en segundo plano y en
  paralelo lo que sea independiente.
- **`agente_libre` corta a los 10 minutos.** Para código usa un `constructor` normal con el modo free
  encendido, no `agente_libre`.
- **Si un agente gratis acaba sin informe** («no report was delivered»), pídeselo con SendMessage o lee
  lo que escribió en disco. A veces escriben el informe como texto en vez de entregarlo.
- **Si el router cae**, el mod manda los agentes a Claude (Sonnet) solo. Dilo en el informe.
- **Código largo o difícil:** dale un plazo; si un constructor gratis lleva 20 min sin cambiar ningún archivo, páralo con TaskStop y pásaselo a Claude. Detalle: `references/operacion.md`.
- **Modelo: el más potente primero y bajada sola.** `oc.py` y `fb.py` empiezan por el mejor gratis de su lista
  y, si se acaba la cuota o hay un error, bajan al siguiente menos potente, también con modelo fijo. No relances a
  mano con otro modelo. Freebuff a 0 h: Glyph Cluster → Solar Pro 4 → Nemotron 3.5 Lightning → Solar Mini 4. Paran
  sin bajar: un modelo que cobraría, freebuff sin red o sin horas legibles, y el bloqueo de política de freebuff.
- **Freebuff: nunca el mismo encargo varias veces seguidas.** El 23-11, 7 envíos casi iguales en 7 minutos dieron
  un strike por «Scripted or automated use» (se reinician a medianoche). El driver ya no reintenta ni cambia de
  modelo tras ese aviso. Las mediciones con repeticiones van por opencode.

## Excusas que ya se oyeron

| Excusa | Realidad |
|---|---|
| «Mando un agente en Fable, por si acaso» | Fable solo orquesta en el hilo; un agente nunca va en Fable (el cerebro lo pasa a Opus). El 19-10 Fable hizo 103 peticiones a 2,5 veces Opus |
| «Leo yo los archivos para el plan» | El hilo reenvía toda la conversación en cada llamada. Lee un Explore gratis |
| «El agente gratis dice que pasa» | El hilo corre el check |
| «Lo hago con agente_libre» | Corta a los 10 min. Constructor con el modo free |
