# Instrucciones para tu Claude Code

Este archivo está escrito para el Claude Code del usuario. Si eres ese Claude: lee todo, haz los pasos en orden y no te saltes las reglas de seguridad del final. Donde el paso diga «pide al usuario», para y espera su respuesta.

`<repo>` es la carpeta de este repositorio. `<motor>` es la carpeta donde el instalador deja el motor (por defecto `~/modelos-libres`).

## Reglas que mandan sobre todo lo demás

- NUNCA leas, imprimas, copies ni pegues en el chat el contenido de `~/.modelos-libres/claves.json`, de `.env` ni de ningún archivo de credenciales. Ni con `cat`, ni con `Read`, ni con `grep`.
- NUNCA pidas al usuario que te escriba una clave o una contraseña en el chat.
- NUNCA escribas ni teclees una contraseña en un inicio de sesión. Lo hace el usuario.
- NUNCA uses una ruta instalada de `~/.claude` (skills, mods, workflows, agentes) como carpeta de trabajo (`cwd`) de opencode o freebuff. Trabajan en una copia.
- NUNCA metas claves, tokens, correos ni datos privados en un encargo a los motores gratis.

## 1. Comprueba los requisitos

Ejecuta y anota el resultado de cada uno:

```
python --version
node --version
npm --version
claude --version
```

- Python debe ser 3.10 o superior.
- Hacen falta Node.js y npm.
- Esto es solo para Windows 10/11. Si el sistema no es Windows, para y díselo al usuario.
- Si falta algo, dile al usuario qué instalar y espera.
- Tu Claude Code debe soportar mods cargados desde `CLAUDE_CODE_PLUGIN_DIRS`. Si no estás seguro, díselo al usuario y sigue: lo comprobarás en el paso 8 con `/modelos`.

## 2. Instalación en seco

Desde `<repo>`:

```
python instalar.py --en-seco
```

Lee la salida. Resúmesela al usuario en pocas líneas: qué carpetas va a crear, qué mods añade a `CLAUDE_CODE_PLUGIN_DIRS` y qué atajos pondrá en la carpeta de npm. Si algo dice «YA EXISTE», avisa: sin `--forzar` no lo pisa. No uses `--forzar` sin permiso del usuario.

Otras opciones, si el usuario las pide: `--sin-settings` (no toca `settings.json`), `--sin-atajos`, `--motor <ruta>`, `--home <ruta>`, `--claude <ruta>`.

## 3. Instala

```
python instalar.py
```

El instalador copia el motor, los mods, las skills, los agentes y el workflow; rellena las rutas; crea `~/.modelos-libres/claves.json` vacío si no existe; añade los mods a `env.CLAUDE_CODE_PLUGIN_DIRS` en `~/.claude/settings.json` (con copia de seguridad) y deja los atajos `claude-libre`.

Al final lista lo que falta en el PATH (`opencode`, `freebuff`, `claude`). Cópiale esa línea al usuario.

## 4. Instala los CLIs

```
npm i -g @opencode/cli
npm i -g freebuff
python -m pip install --user pywinpty pyte
```

Si `npm i -g @opencode/cli` falla porque el paquete cambió de nombre, busca el nombre vigente y usa el que dé el comando `opencode`. Después comprueba que `opencode` y `freebuff` están en el PATH (`where opencode`, `where freebuff`). Si no, repite el paso 3 tras abrir una terminal nueva, o dile al usuario que añada la carpeta global de npm (`npm prefix -g`) al PATH.

## 5. Inicios de sesión: los hace el usuario

Pide al usuario, con estas palabras o parecidas:

> Abre una terminal normal (fuera de Claude Code). Escribe `opencode`, inicia sesión y ciérralo. Después escribe `freebuff`, inicia sesión y ciérralo. Avísame cuando termines.

No abras estos programas tú. No intentes automatizar el inicio de sesión. Espera la confirmación.

## 6. Claves: las pega el usuario

Abre el archivo vacío en el editor del usuario (por ejemplo `notepad "$HOME\.modelos-libres\claves.json"`) y pide:

> Pega tus claves en `~/.modelos-libres/claves.json` tú mismo, siguiendo `docs/CLAVES.md`. No me las escribas a mí. Guarda el archivo y avísame.

Reglas:

- Lo que tú puedes mirar es `claves.example.json` del repo, que no tiene valores.
- No abras `claves.json`. No pidas ver ninguna clave.
- Para saber si funcionan, usa la prueba del paso 9, que solo imprime qué modelos responden.

## 7. Variable de privacidad `MODELOS_LIBRES_PRIVADO`

El router quita de lo que envía a proveedores gratis los términos de esta variable (separados por comas) y reemplaza cada uno por `[redactado]`. Si no la defines, usa valores de prueba que no protegen nada tuyo.

1. Pide al usuario su correo y su nombre de usuario (el de Windows y el de git, si son distintos). Pídelos en el chat; no son secretos, pero no los escribas en ningún archivo del repo.
2. Defínela para su cuenta de Windows, con esos valores separados por comas y sin espacios:
   ```
   setx MODELOS_LIBRES_PRIVADO "correo@ejemplo.com,mi-usuario"
   ```
   (sustituye por sus valores reales).
3. Dile que debe reiniciar Claude Code, y cerrar y volver a abrir la terminal, para que el router la herede.
4. Si el router ya estaba en marcha: `claude-libre --detener`, para que arranque de nuevo con la variable.

## 8. Reinicia y abre `/modelos`

Pide al usuario:

> Cierra Claude Code y ábrelo de nuevo. Escribe `/modelos`.

Debe aparecer el panel a la derecha (si la terminal es estrecha, ensancha la ventana). Si el comando no existe, vuelve al paso 3 y comprueba `env.CLAUDE_CODE_PLUGIN_DIRS` en `~/.claude/settings.json` (solo esa clave; no abras el resto del archivo si tiene otras cosas privadas).

Si el panel dice que el router no responde: `/modelos arrancar`, o en una terminal `claude-libre --router`.

Para que los subagentes y los motores gratis salgan por el router: `/modelos aqui`.

## 9. Prueba

```
claude-libre --estado
python <motor>\router\sondear.py
```

`claude-libre --estado` dice si el router vive y en qué modo. `sondear.py` prueba en vivo cada modelo del catálogo (respuesta y llamada a herramienta) e imprime cuáles funcionan. Gasta peticiones de tus cuotas gratis: no lo repitas sin motivo. Ejecuta primero `python <motor>\router\sondear.py --help` para ver cómo acotarlo (`--nivel`, `--solo`).

Dile al usuario qué modelos respondieron y cuáles no. Los que no, suelen faltar de clave: indícale qué clave falta (por el nombre del proveedor), sin tocar el archivo.

Prueba opcional de los motores, en una carpeta de prueba nueva (no en `~/.claude` ni en un proyecto real):

```
python <motor>\opencode\oc.py hacer --cwd "<carpeta-de-prueba>" --texto "Crea hola.py que imprima hola" --max-s 300
```

## 10. Adapta las skills y el workflow a este usuario

Las skills y el workflow instalados traen marcas de otro entorno. Edita las copias instaladas (nunca el repo) en `~/.claude/skills/free`, `~/.claude/skills/freegrupo` y `~/.claude/workflows/motores-gratis.js`:

1. **Carpeta prohibida.** Toda carpeta con `privado` en su ruta se rechaza como `cwd`, para que nunca llegue a un modelo gratis (busca `'privado'` en el workflow y `"privado"` en `freegrupo.py`). Pregunta al usuario qué carpetas suyas son privadas (proyectos de clientes, finanzas, documentos personales…) y añádelas a esas listas, o pídele que las renombre con `privado`. También está en `~/.claude/skills/freegrupo/scripts/freegrupo.py`.
2. **Ruta de memoria.** El instalador ya pone tu usuario de Windows en la guardia del workflow (`C--Users-<usuario>`). Compruébalo si cambiaste `--home`.
3. **Nombres.** Las skills hablan de «el usuario». Si el usuario quiere, sustituye por su nombre.
4. **Rutas del sistema.** Si en las skills ves otras rutas que no existen en este PC (por ejemplo una carpeta de un hub de CLIs), no las uses: avisa al usuario.

Después de editar una skill: `/reload-skills`. Un cambio en el código de un mod se recarga solo; para forzarlo, `/reload-plugins`. No hace falta cerrar Claude Code para aplicar arreglos a drivers, agentes o skills.

## 11. Cuenta al usuario qué ha quedado

Termina con un resumen corto:

- Qué se instaló y dónde.
- Qué CLIs están en el PATH y cuáles faltan.
- Qué modelos respondieron en la prueba.
- Que los planes gratis pueden guardar y usar para entrenar lo que se les envía: nunca claves ni datos privados.
- Cómo usarlo: `claude-libre`, `/modelos`, `/free on`, `/opencode <tarea>`, `/freebuff <tarea>`.

## Reglas de seguridad al usar los motores gratis

- La carpeta de trabajo de opencode, freebuff, `/freegrupo` y el workflow es siempre una **copia** de un proyecto, o una carpeta de prueba. Nunca `~/.claude`, `~/.modelos-libres`, `~/.ssh`, tu home ni la raíz de tus proyectos.
- Los encargos no llevan claves, tokens, `.env`, correos ni contraseñas. Si el encargo las necesita, esa parte la haces tú (Claude), no un modelo gratis.
- Lo que devuelve un agente gratis no es evidencia. Comprueba con el test o lee el archivo antes de dar algo por hecho.
- No relances el mismo encargo a freebuff varias veces seguidas: da un aviso de uso automatizado.
- No mates procesos por nombre (`taskkill /im python.exe`). Usa `oc.py parar <ID>`, `fb.py parar <ID>` o `claude-libre --detener`, que cortan por PID exacto.
- Los modelos gratis son flojos en tareas de criterio (diseño, decisiones, análisis). Esas se quedan en Claude.
- `agente_libre` con `permisos: edicion` ejecuta comandos sin pedir permiso: solo en carpetas de prueba.
