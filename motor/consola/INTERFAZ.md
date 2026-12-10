# Consola lateral: lo que se ve y cómo se maneja (contrato v2, huella 3b5b)

Este documento fija la interfaz común de los mods `opencode` y `freebuff` (tareas T5 y T6) y del arnés de
prueba (T7 y T8), para que encajen sin verse el código. `<motor>` es `opencode` o `freebuff`.

## Órdenes

- `/<motor>` a secas abre (o enseña) la pestaña del motor y no manda nada.
- `/<motor> <texto>` manda `<texto>` al motor. Corre también con Claude a media respuesta (`immediate: true`).
  El comando VUELVE AL MOMENTO con `→ mensaje enviado` (solo abre la pestaña): el envío a `consola.py` corre aparte,
  en una cola propia del mod que respeta el orden de escritura. Si no sale, el aviso va a la pestaña y al chat
  (`$.ui.log`) y, si venía del campo, el texto vuelve al campo. El Intro del campo también vuelve al momento
  (el campo queda vacío y el envío va aparte). Tiempos medidos de `consola.py enviar` entero: 0,6 s; primera línea
  de progreso del motor 0,16 s después (≈ 0,8 s en total, con el lanzador WMI).
- Solo son órdenes, y nunca van al motor, cuando son el mensaje ENTERO: `on`, `on <modelo>`, `off`, `auto`,
  `estado`, `probar`, `nuevo`, `cerrar`, `cd <ruta>`, `modelo <nombre>`. Cualquier otro texto, aunque empiece
  por una de esas palabras (`nuevo archivo: crea x`), es un mensaje para el motor.
  - `on`, `off`, `auto`, `estado` y `probar` hacen lo de hoy.
  - `nuevo` borra la conversación de esa pestaña (la próxima empieza de cero).
  - `cerrar` cierra la pestaña y, en freebuff, el proceso que siga abierto.
  - `cd <ruta>` cambia la carpeta de trabajo de esa pestaña.
  - `modelo <nombre>` fija el modelo de esa pestaña.

## La pestaña (Pane, `id` `consola-<motor>`, `title` `<motor>`)

De arriba abajo:

1. Fila de carpeta: `carpeta: <ruta completa>`. El Pane desplaza todo su árbol (no hay filas fijas), así que la fila va ARRIBA
   y se repite justo encima del campo: pegada al final, la carpeta siempre está a la vista. Las notas `carpeta cambiada a <ruta>`
   llevan siempre la ruta.
2. La conversación: cada mensaje tuyo (`tú: …`), sus líneas de progreso en vivo, el tiempo y la respuesta
   completa del motor (`final.md`). Las líneas de progreso salen tal cual las deja el motor
   (`paso N · <herramienta> <objetivo> · <s> s`, con `· bloqueado: fuera de la carpeta` o `· error: <motivo>`
   cuando toca); una línea vieja `… [completed]` se muestra como `paso N · …`. El tiempo: mientras trabaja,
   `trabajando · 1 min 12 s` (se pone al día cada 1,5 s); al acabar, `terminó en 1 min 42 s` (el tiempo real,
   sin descontar nada; si el progreso ya trae esa línea no se repite) o `paró tras …` si no acabó bien. Si lleva
   3 min sin escribir nada y no está esperando, avisa: `sin novedades desde hace 3 min 20 s: puede estar pensando
   o esperando un permiso … Si no avanza, escribe /<motor> nuevo y repite el encargo.` Si espera por la carpeta, sale una línea
   `carpeta ocupada: <otro motor> está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela`
   (`cerrar` pide `parar` a los trabajos que siguen esperando la carpeta sin haber empezado; uno que ya trabaja o
   que espera por cuota sigue). Si no queda modelo gratis, sale
   `sin modelo gratis: <motivo>`.
3. El campo de texto (`Input`, `key` `campo`), con el placeholder `Escribe a <motor> y pulsa Intro`.
   Intro manda el texto como `/<motor> <texto>`, pero sin pasar por el chat: no crea fila en el
   transcript y Claude no lo ve.
4. El botón `Cerrar` (hace lo mismo que `/<motor> cerrar`).

- La conversación se pinta ENTERA, sin recortar: el Pane la desplaza con la rueda, las flechas y RePág/AvPág
  (con el campo y `Cerrar` al final del árbol). Se queda pegada al final (`$.ui.scroll({ to: 'end' })`) al abrir,
  al mandar y cuando llega texto nuevo, salvo que la persona haya subido. Las filas de los mensajes ya terminados
  se calculan una vez por ancho, para que una conversación larga siga pintándose rápido.
- El tiempo en vivo se redibuja en cada vuelta de seguimiento (cada 1,5 s, `$.ui.invalidate('ui.render')`) y corre
  con el reloj local aunque el motor repita el mismo número.
- Se abre con `columns` = 45 % del terminal. La persona la ensancha arrastrando el borde.
- No se abre sola: solo con `/<motor>` o `/<motor> <texto>`.

## Al acabar cada mensaje

- Formato de tiempo único, en la pestaña y en el chat: `16 s` por debajo de 1 min, `1 min 42 s` por encima y
  `1 h 2 min` a partir de 1 h (un minuto o una hora justos: `1 min`, `1 h`).
- Una línea en el chat con `$.ui.log` (Claude no la recibe), de 140 caracteres como mucho (consola.py la deja en
  128 y Claude Code antepone `opencode: `): `terminó en <X> · <inicio de la respuesta> · entera en la pestaña`.
  El inicio es la primera línea con texto de `final.md`, sin marcas de markdown y recortada con `…`.
  Por ejemplo: `opencode: terminó en 1 min 42 s · Listo: creé saludo_oc.py y su test · entera en la pestaña`.
  Los archivos cambiados ya no van en la línea: los enseña la pestaña.
- Si la respuesta no tiene texto: `terminó en 7 s · sin texto en la respuesta`.
- Si para sin modelo: `opencode paró: <aviso de una línea>` (por ejemplo `opencode paró: sin modelo gratis: todos enfriados`).
- Si falla: `opencode falló: <error de una línea>`.
- La respuesta sale en la pestaña en la vuelta de sondeo (cada 1,5 s) siguiente a que el motor acaba: ≤ 5 s en la práctica.

## Lo que lee Claude

- Una herramienta por motor: `opencode_resultado` y `freebuff_resultado`. Entrada `{ ultimos?: number }`.
  Por defecto: toda la conversación actual de esa pestaña (desde el último `nuevo`), 10 mensajes como mucho.
- Devuelve `consola.py leer`: los últimos mensajes con su texto, el estado, el modelo, la duración, la respuesta
  ENTERA de `final.md` (sin recorte por líneas; solo un tope de seguridad de 200.000 caracteres, y si se pasa dice
  la ruta de `final.md`) y los archivos cambiados. Lo mismo vale para el `final` de `consola.py estado`.
- Una sola línea en el system prompt, por cada mod: que `/<motor> …` lo hace ese motor y no Claude, y que
  para saber qué hizo use `<motor>_resultado`.

## Lo que `consola.py seguir` y `estado` añaden (T3 motores-perfectos)

- `segundos`: duración del trabajo. Sale de `segundos` en `estado.json` si el motor lo dejó; si no, de
  `fin - inicio`; si sigue en marcha, `ahora - inicio` (en vivo). Un trabajo viejo sin esos campos sirve igual.
- `espera_cuota_s` (si el motor lo deja) y `sin_novedad_s` (segundos desde el último cambio de `progreso.log`, solo en marcha).
- `linea_chat` con el formato de arriba.

## Notas de la pestaña

- Una orden del OTRO motor escrita en el campo (`/freebuff estado`) deja una nota `freebuff: …` en la pestaña.
  La nota se va sola al teclear, al mandar un mensaje a este motor o a los 20 s.
- Un mensaje libre mandado al otro motor (`/freebuff <texto>`) que no contesta `→ mensaje …` (por ejemplo
  «sigue con el mensaje anterior») no llegó: el texto vuelve al campo.
- Carpeta ocupada o cuota: sale `esperando: …` (con cuenta atrás si el motor la da) y la pestaña no se cuelga.

## Carpeta y conversación

- En cada llamada el mod pasa la carpeta y el id de la sesión de Claude Code.
- Si la sesión de Claude Code es nueva, la carpeta de la pestaña vuelve a la de la sesión. El historial se queda.
- `cd <ruta>` cambia la carpeta y empieza una conversación nueva del motor en la carpeta nueva. El historial
  de la pestaña se queda, con una línea `carpeta cambiada a <ruta>`.
- Si el motor de esa pestaña sigue con un mensaje anterior, el nuevo ENTRA EN COLA (FIFO por motor): `consola.py enviar`
  contesta `{ ok, en_cola: true, n, posicion }`, el comando dice `→ mensaje N en cola: se manda solo cuando acabe el
  anterior` y la pestaña pinta `en cola: <texto corto>`. La cola vive en disco, en `~/.consola-lateral/<motor>.json`
  (mensajes con `estado: "en_cola"`, sin `trabajo_id`). Quien sigue el trabajo la recoge: al acabar el actual,
  `seguir`, `estado` y `leer` (todo lo que toma el candado) lanzan el primero de la cola en la MISMA conversación
  (`--sesion`/`--continuar` del anterior) y `seguir` devuelve `siguiente: <trabajo_id>` para que la pestaña lo siga sin
  parar el reloj. Si nadie lo sigue (Claude Code cerrado), sale en cuanto se vuelve a abrir y llega el primer `estado`.
  Un mensaje de la cola que no se puede lanzar queda en `estado: "error"` con su motivo. `nuevo`, `cerrar` y `cd`
  vacían la cola (`cola_vaciada: N`); `leer` y `opencode_resultado` listan los mensajes en cola.
- Si el que ocupa la carpeta es el OTRO motor, el mensaje sí se manda y espera solo (lo hace el driver).
- `cerrar` NUNCA para un trabajo en marcha: el trabajo acaba aunque cierres la pestaña o Claude Code.

## Disco

- Conversación de cada pestaña: `~/.consola-lateral/<motor>.json`.
- Candados de carpeta: `~/.consola-lateral/carpetas/`.
- Trabajos: los de siempre, `~/.opencode-mod/trabajos/<id>/` y `~/.freebuff/trabajos/<id>/`.
- `estado.json` de cada trabajo lleva además:
  - `archivos_cambiados` (lista de rutas relativas visibles);
  - `sesion` (opencode: el `sessionID`; freebuff: el id de la conversación de `chats/`);
  - `consola: true`.
