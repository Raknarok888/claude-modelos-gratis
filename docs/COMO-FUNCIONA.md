# Cómo funciona

## El camino de una petición

```
 Claude Code (tu sesión)
   |
   |  mod "modelos": mira cada subagente que va a salir (evento agent.spawn)
   |    - modo free encendido  -> lo reescribe al nivel gratis que toca (libre/codigo, libre/razonar...)
   |    - agente opencode/freebuff -> siempre libre/rapido
   |    - hilo principal, Plan, model "fable" -> se queda en Claude
   v
 Router local  127.0.0.1:8795   (motor/router/router.py, solo Python estándar)
   |  quita datos privados (git status, correo, sk-ant-, MODELOS_LIBRES_PRIVADO)
   |  traduce opus/sonnet/haiku a un nivel y elige el primer modelo sano de la lista
   |  si falla: el siguiente modelo, de otro proveedor si se puede
   v
 Proveedores gratis: NVIDIA, Gemini, OVH, Z.ai, Ollama Cloud, OpenRouter...
   (los que declare motor/catalogo.json y para los que tengas clave)


 Tareas de código delegadas:

 Claude Code --(agente "opencode" o "freebuff", /opencode, /freebuff, /freegrupo, workflow)
   |
   v
 Drivers: motor/opencode/oc.py   motor/freebuff/fb.py
   |   encargo -> carpeta de trabajo (copia) -> modelo gratis del propio CLI
   v
 opencode (oculto)   freebuff (en una terminal oculta, ConPTY)
```

Los dos caminos son independientes. El router da modelos gratis a Claude Code (subagentes, `claude-libre`, `consultar`). Los drivers dan a Claude un agente de código que usa los planes gratis de opencode y freebuff. El agente lector que los lanza sí pasa por el router, por un modelo gratis rápido, para que ni el lector gaste créditos.

## Las piezas

**Router** (`motor/router/router.py`). Servidor HTTP local que habla el formato de la API de Anthropic. Lee los proveedores y los modelos de `motor/catalogo.json` y lo recarga solo cuando cambia. Las claves vienen de variables de entorno que acaben en `_API_KEY`, de `~/.modelos-libres/claves.json` o del `auth.json` de opencode. Solo acepta proveedores por `https`. Su registro de peticiones (`~/.modelos-libres/peticiones.jsonl`) no guarda el contenido de los mensajes. `router/fallos.py` resume por qué falla cada modelo.

**Lanzador** (`motor/lanzador/`). `claude-libre` arranca el router si hace falta y abre Claude Code en un perfil ligero (sin MCP, sin skills, sin tu memoria), porque un modelo gratis no admite el contexto completo de un Claude Code normal. Su prompt está en `libre_prompt.md`. También quita del entorno variables con claves o tokens.

**Mods** (`claude/mods/`), plugins de Claude Code cargados desde `CLAUDE_CODE_PLUGIN_DIRS`:

- `modelos`: el panel `/modelos`, las herramientas `consultar`, `agente_libre` y `modo_free`, y la reescritura de subagentes.
- `opencode` y `freebuff`: las pestañas y los comandos `/opencode` y `/freebuff`.

**Skills, agentes y workflow**. `free` enciende el modo free y reparte el trabajo. `freegrupo` reparte N tareas entre los dos motores. Los agentes `opencode` y `freebuff` son los lectores que llaman a los drivers. `motores-gratis.js` hace tandas con revisión y escalera.

## Niveles y respaldo

Claude Code pide `opus`, `sonnet` o `haiku`. El router lo traduce:

| Pide | Nivel |
|---|---|
| `opus`, `fable` | Difícil (`dificil`) |
| `sonnet` | Medio (`medio`) |
| `haiku` | Fácil (`rapido`) |

El modo free añade `codigo`, `razonar` e `investigar`. Cada nivel es una lista ordenada en `catalogo.json`. El orden se puede cambiar: por nota publicada (`potencia`) o por aciertos medidos (`fiable`).

Qué pasa cuando un modelo falla:

1. **Primero**, el router pasa al siguiente modelo del nivel. Si es posible, de otro proveedor, para que no caigan a la vez.
2. **Un modelo colgado** se corta a los 200 s sin respuesta y se pasa al siguiente.
3. **Apartado automático**: un modelo con 8 intentos o más y un 80 % de fallos o más en 24 h se aparta 12 h; luego se le da un intento de prueba. También hay una lista negra manual en `catalogo.json`.
4. **Respaldo entre niveles**: si fallan todos los de un nivel, el router prueba hasta 3 modelos gratis sanos de otros niveles (`respaldo_libre` en `catalogo.json`).
5. **Última red**: en modo free, si también esos fallan, Claude Code puede reintentar el agente con Sonnet en tu cuenta. Es la única vía por la que un agente gratis acaba gastando créditos. Los agentes `opencode` y `freebuff` nunca caen: el mod los corta. `free.py informe` cuenta si hubo caída.
6. **Si el router no responde**, el mod manda los agentes normales a Claude y rechaza los agentes `opencode` y `freebuff`.

Dentro de cada driver hay otra escalera propia:

- `oc.py`: cadena de modelos `-free` de opencode, del más potente al menos. Ante un 429 espera lo que diga el aviso (tope 120 s) y reintenta el mismo modelo con la misma conversación; si vuelve a fallar, baja al siguiente. Un modelo retirado se salta al momento. Si cae todo: estado `parado`, con lo que llevaba hecho.
- `fb.py`: con `--consola` solo modelos a 0 horas de saldo, del más potente al menos. Misma lógica de espera, reintento y bajada; también cambia de modelo si la cola de freebuff es demasiado larga. Un bloqueo de política de uso de freebuff no se reintenta.

## Modos de sesión

- `claude-libre`: la sesión va siempre por el router en modo libre.
- `claude-libre --hibrido`: tu Claude de siempre, pasando por el router en modo Anthropic. Con el paso automático (`/modelos auto on`), si Anthropic dice que no quedan créditos, pasa a modo libre. Este modo manda el token de tu suscripción por el router local; es opcional y no se ha podido probar contra un agotamiento real de créditos.
- Sesión normal con `/modelos aqui`: pasa por el router; los subagentes de buscar y leer salen gratis y el hilo principal sigue en Claude.

## Dónde guarda datos

| Carpeta | Qué hay |
|---|---|
| `~/.modelos-libres/` | `claves.json` (tus claves, solo tuyas), `peticiones.jsonl` (registro del router sin contenido), estado del router |
| `~/.opencode-mod/` | `trabajos/<id>/` de cada trabajo de opencode (`estado.json`, `progreso.log`, `final.md`), `modo.json`, `disponibles.json` (qué modelos están enfriados) |
| `~/.freebuff/` | `trabajos/<id>/` de cada trabajo de freebuff (también `pantalla.txt`), `modo.json` |
| `~/.freegrupo/runs/` | copias de trabajo y resultados de `/freegrupo` |
| `~/modelos-libres/` | el motor instalado (cambia con `--motor`) |
| `~/.claude/{mods,skills,agents,workflows}` | lo instalado en Claude Code |
| `<carpeta de trabajo>/.free/` | el encargo que escribe cada agente (se saca de git solo) |

Variables de entorno que el sistema lee: `MODELOS_LIBRES_PRIVADO` (términos a quitar), las `*_API_KEY` que declare el catálogo, y para los drivers `OC_HOME`, `OC_BIN` y algunas de ajuste de tiempos (`OC_ENFRIAR_H`, `OC_ESPERA_TOTAL_S`).

## Qué no se ha verificado

Lo dice el propio `motor/README.md`:

- El paso automático cuando Anthropic dice que no quedan créditos se probó contra un Anthropic simulado.
- El panel se probó con pruebas de texto y sesiones sin pantalla; poca gente lo ha visto en una terminal real.
- Los límites de varios planes gratis no son públicos y cambian. Si un modelo desaparece o empieza a cobrar, el catálogo se edita (`motor/catalogo.json`) y `motor/listas/retirados-*.json` explica cómo volver a ponerlo.

Anthropic no da soporte a usar Claude Code con modelos que no son suyos. Este sistema es una herramienta comunitaria y puede romperse con una actualización de Claude Code.
