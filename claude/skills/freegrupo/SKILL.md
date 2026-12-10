---
name: freegrupo
description: "Usar cuando el usuario escriba /freegrupo, «freegrupo», «repártelo entre los gratis», «que lo hagan opencode y freebuff a la vez», «varias tareas en paralelo con los gratis» o «que Claude haga lo menos posible» en tareas de código. Reparte N tareas entre opencode (3 sesiones) y freebuff (1 sesión) en paralelo, las revisa con el check y un modelo gratis, reintenta con el otro motor y deja para Claude solo lo que no se resolvió. Gasta 0 tokens de Claude hasta el resumen. No usar para investigar (investigar), para tareas con datos privados ni para una sola tarea pequeña que Claude hace en un minuto."
---

# freegrupo

Claude hace lo mínimo: escribir las tareas, lanzar un comando y leer un resumen de 10 líneas. El trabajo, el check,
la revisión y los reintentos los hace `scripts/freegrupo.py` con modelos gratis. Ningún agente de Claude.

`fg` = `python "__HOME__/.claude/skills/freegrupo/scripts/freegrupo.py"`

## Flujo

1. **Partir el pedido en tareas independientes**, cada una con un check que falle hoy y pase al terminar (pytest,
   `cargo test`, `npm test`). Una tarea por archivo o función; dos tareas que tocan el mismo archivo no se
   mezclan bien al aplicar. Sin check, la tarea sale «sin verificar», nunca «cumple».
2. **Escribir `tareas.json`** en el scratchpad (con Write, no heredoc):
   ```json
   {"cwd": "C:/ruta/proyecto", "check": "python -m pytest -q",
    "tareas": [{"id": "suma", "encargo": "…"}, {"id": "csv", "encargo": "…", "check": "python -m pytest -q tests/test_csv.py"}]}
   ```
   `motor` por tarea es opcional (`opencode` o `freebuff`); sin él, 3 de cada 4 van a opencode.
3. **Lanzar en segundo plano** (Bash con `run_in_background`): `fg correr --tareas <ruta>`.
   Opciones: `--vueltas 2` (intentos por tarea, alternando motor), `--plazo-min 20`, `--revisor libre/razonar`.
   Atajo sin JSON: `fg correr --cwd DIR --check "…" --tarea "…" --tarea "…"`.
4. **Esperar el aviso** sin sondear. Luego leer solo `RESUMEN.md` (lo imprime el propio comando o `fg estado`).
5. **Aplicar lo que cumple** en la carpeta original: `fg aplicar <run> <id>`. Después correr el check en la
   carpeta original (el agente no es evidencia; el check sí).
6. **Solo las «para Claude»**: leer su `motivo` y su `cambios.patch` en `~/.freegrupo/runs/<run>/<id>/`, y
   arreglarlas Claude o relanzarlas con un encargo más preciso.

## Qué hace el programa

| Paso | Cómo |
|---|---|
| Aislar | Copia la carpeta a `~/.freegrupo/runs/<run>/<id>/copia` sin `.git`, `.env*`, claves, `*.pem`, `node_modules`; `git init` para el diff. El original no se toca hasta `aplicar` |
| Repartir | Hilos en paralelo; cupo 3 opencode y 1 freebuff a la vez. freebuff va con `--consola` (solo modelos a 0 h) |
| Check | Lo corre el programa en la copia (`timeout 280`). Si falla o no hay cambios, no gasta revisor |
| Revisión | Un modelo gratis del router (`libre/razonar`) lee encargo + check + diff y devuelve `{"cumple", "problemas"}`. Busca tests trucados |
| Reintento | Falla → el otro motor, en la misma copia, con los problemas en el encargo (nunca el mismo texto: evita el strike de freebuff) |
| Resultado | `cumple` (check 0 y revisor sí), `sin_verificar` (sin check), `para_claude`, `rechazada` |
| Salida | `RESUMEN.md` (≤ 10 líneas), `resultados.json`, por tarea `cambios.patch`, `intentoN_<motor>/` con `encargo.md`, `motor.log`, `revision.json` |

## Reglas

- **Nada privado.** El programa rechaza encargos que nombren `.env`, claves, credenciales, contraseñas o tokens, y
  carpetas como `__HOME__`, la raíz de `proyectos`, `~/.claude`, `~/.ssh`, y cualquier carpeta con «privado» en el nombre.
  Trabaja siempre sobre un proyecto concreto.
- **Si el resumen dice `tokens de Claude: ver aviso`**, el router mandó alguna revisión a Claude: decirlo al usuario.
- **Sin router** (`127.0.0.1:8795`) el revisor falla y todo sale «para Claude»: `/modelos aqui` lo levanta.
- Tareas de criterio (diseño, medir estrategias, sesgos) no van aquí: los gratis aciertan el código y fallan el
  criterio.
- Pruebas del programa: `python -m pytest -q "__HOME__/.claude/skills/freegrupo/tests"` (motores falsos).
