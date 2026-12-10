# Compatibilidad: Claude Code con modelos que no son de Anthropic

Fecha: 2026-10-18. Para el usuario. Etiquetas: **VERIFICADO** (comprobado en la fuente primaria o medido hoy),
**REPORTADO** (lo dice un informe o un tercero, sin comprobar), **AUTOINFORMADO** (cifra del propio vendedor).
Cuando un informe y su revisión discrepan, manda la revisión; y las medidas hechas hoy con tus claves mandan sobre todo.

## 1. La idea en 5 líneas

1. Claude Code habla con su servidor en un formato (el de Anthropic). Cualquier servidor que hable ese formato sirve.
2. Se cambia de servidor con variables de entorno: `ANTHROPIC_BASE_URL` (a dónde) y `ANTHROPIC_AUTH_TOKEN` (con qué clave).
3. Algunos proveedores ya hablan ese formato (sección 3): no hace falta nada más. Los demás necesitan un traductor (proxy, sección 2).
4. Las variables se leen al arrancar: un Claude Code = un servidor. Para mezclar proveedores en una sesión hace falta un proxy local.
5. Anthropic no da soporte a esto (sección 4), así que puede romperse con una versión nueva. VERIFICADO: https://code.claude.com/docs/en/llm-gateway

## 2. Lo que ya existe en GitHub

Estrellas y fechas medidas el 2026-10-18 (API de GitHub). Veredicto: USAR / PIEZA (sirve para copiar una idea o usar en parte) / IGNORAR.

| Nombre | Estrellas | Para qué sirve | Riesgo | Veredicto |
|---|---|---|---|---|
| [cc-switch](https://github.com/farion1231/cc-switch) | 145.832 | App de escritorio con icono en la bandeja del sistema: cambias de proveedor con un clic, con failover y panel de uso. Es lo más parecido al «apartado en la esquina». Instalador .msi para Windows. | Reescribe tu settings.json (hace copia). README lleno de patrocinadores revendedores. Falsos positivos de Defender, ya cerrados. «Sin reiniciar» es AUTOINFORMADO. | USAR (probar primero) |
| [Claude Code Router v3](https://github.com/musistudio/claude-code-router) | 37.744 | Proxy local con ventana web: rutas, reintentos, registro de uso, elegir modelo por subagente. | 937 problemas abiertos. Problema 1753: no arranca en Windows 11 con Node 24, igual que tu PC; arreglo probable sin confirmar. Prueba obligatoria: `ccr start` y ver que abre el puerto 3456. | PIEZA |
| [LiteLLM](https://github.com/BerriAI/litellm) | 61.504 | Proxy en Python con más de 100 proveedores, claves y presupuestos. | VERIFICADO: el 24-03-2026 las versiones 1.82.7 y 1.82.8 en PyPI llevaban un ladrón de credenciales (ya retiradas). Instalar versión fijada, en entorno aislado. | PIEZA |
| [Bifrost](https://github.com/maximhq/bifrost) | 8.917 | Proxy en Go, un comando (`npx`), documentación propia para Claude Code. | Su lanzador descarga el programa sin comprobar firma: fijar versión. Probado solo hasta Claude Code 2.1.212; tú tienes 2.1.303. Empuja a su versión de pago. | PIEZA |
| [OmniRoute](https://github.com/diegosouzapw/OmniRoute) | 78.129 | Proxy con catálogo de proveedores gratis, cuota en vivo y modo automático. | Repo de 8 meses con muchas estrellas. Instalador sin firmar. Kaspersky lo marcó (cerrado como completado). Cifras de tokens AUTOINFORMADAS. | PIEZA (como lista de gratis) |
| [free-claude-code](https://github.com/Alishahryar1/free-claude-code) | 61.517 | Proxy con ventana, ~60 proveedores (NVIDIA NIM, OpenRouter...), un modelo por nivel (opus/sonnet/haiku). | Licencia AGPL. Se instala con un script remoto de PowerShell: leerlo antes. «1.300 M de tokens gratis» es AUTOINFORMADO. | PIEZA |
| [CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI) | 55.621 | Convierte suscripciones (Codex, Gemini...) en una API. | Usa el login de tus suscripciones: riesgo de que te bloqueen la cuenta. Malwarebytes lo marcó (el autor dice que es falso positivo). | PIEZA (mejor no) |
| [opencodex](https://github.com/lidge-jun/opencodex) | 17.564 | Proxy universal para Codex y Claude Code. | 17k estrellas en 4 meses; instalador sin firmar; solo se leyó el README. | PIEZA |
| [9router](https://github.com/decolua/9router) | 31.022 | Router con niveles suscripción-barato-gratis. | ALTO: Kaspersky lo marcó como troyano, socket.dev como malware; los avisos se cerraron sin resolver (VERIFICADO). Cambia el archivo hosts y se autoarranca (REPORTADO). | IGNORAR |
| [claude-code-mux](https://github.com/9j/claude-code-mux) | 516 | Proxy con etiquetas de subagente. | Archivado (VERIFICADO): sin mantenimiento. | IGNORAR |
| [claude-worker-proxy](https://github.com/glidea/claude-worker-proxy) | 276 | Convierte Gemini/OpenAI a formato Claude, en un Worker de Cloudflare. | Necesita cuenta de Cloudflare; README patrocinado. | IGNORAR |
| [ccproxy](https://github.com/starbaser/ccproxy) | 355 | Ganchos sobre Claude Code. | En Windows solo con WSL2 (tú no lo quieres). | IGNORAR |
| [fuergaosi233/claude-code-proxy](https://github.com/fuergaosi233/claude-code-proxy) | 2.798 | Proxy mínimo Python, modelo grande/pequeño. | Sin cambios desde marzo 2026. | PIEZA (solo para aprender) |
| [mods oficiales de Claude Code](https://code.claude.com/docs/en/plugins/mods/reference.md) | (docs) | Paneles, banda sobre el prompt y ganchos dentro de Claude Code. Base del panel propio. Ya tienes los mods `cerebro` y `panel-agentes`. | Solo con pantalla ancha (144+ columnas) para barra lateral. | USAR |

Descartados con motivo breve: NadirClaw (licencia no comercial), BitRouter (alpha), Lynkr (pensado para Ollama local, sin GPU), 1rgs/claude-code-proxy (sin licencia), one-api y Portkey (parados), Higress (excesivo), new-api (para servir a terceros).
Aviso común a todo proxy: ve tus prompts y tus claves. No pongas claves de pago ni de trading en el mismo proceso. (Informe L1, REPORTADO.)

## 3. Proveedores que hablan formato Anthropic sin proxy

Receta base (todos): `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN=<tu clave>` y `ANTHROPIC_API_KEY` vacía. Lo cambian al arrancar, no en caliente.

| Proveedor | Dirección | Modelos y receta | Gratis |
|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api` | Variables de arriba + `/logout` si antes entraste con Anthropic. Con `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1` el `/model` lista sus modelos (VERIFICADO). OpenRouter avisa: solo garantizado con el proveedor Anthropic. [Guía](https://openrouter.ai/docs/guides/guides/claude-code-integration) | 16 modelos `:free`, ninguno de DeepSeek, Kimi, GLM ni Qwen. Límite: 20/min y 50/día (1.000/día si compraste 10 créditos). [Límites](https://openrouter.ai/docs/api-reference/limits) |
| Ollama (nube) | `https://ollama.com` | Token = tu clave de Ollama. [Guía](https://docs.ollama.com/integrations/claude-code) | Plan gratis: cantidad no publicada, 1 petición a la vez. MEDIDO hoy con tu clave: 7 modelos responden (gpt-oss:120b, gpt-oss:20b, nemotron-3-super, nemotron-3-ultra, nemotron-3-nano:30b, gemma4:31b, beam). Piden pago (402): DeepSeek, GLM, Kimi, MiniMax, Mistral Large 3 y Muse Spark Open. mistral-large-4 aún no está (403) y kimi-k2.5 se retiró el 31-07-2026 (410). |
| Ollama / LM Studio (en tu PC) | `http://localhost:11434` / `:1234` | Token `ollama` / `lmstudio`. | Gratis, pero con 16 GB y sin GPU irá muy lento (SUPUESTO). Modelos pequeños fallan con herramientas (REPORTADO). |
| DeepSeek | `https://api.deepseek.com/anthropic` | opus -> `deepseek-v4-pro`; sonnet y haiku -> `deepseek-flash`. Ojo: `deepseek-v4-flash` NO existe, da error. Un nombre que no empiece por `claude` da error 400. [Guía](https://api-docs.deepseek.com/guides/anthropic_api) | No: de pago barato (flash 0,15/0,60 USD por millón; el doble en horas punta). |
| Kimi (Moonshot) | `https://api.moonshot.ai/anthropic` | `kimi-k3[1m]`, `kimi-k2.7-code`. Las variables van en settings.json. [Guía](https://platform.kimi.ai/docs/guide/claude-code-kimi) | No mencionado. Kimi Code exige membresía de pago. |
| Z.ai (GLM) | `https://api.z.ai/api/anthropic` | `glm-5.3[1m]`, `glm-5.3-flash[1m]`; `API_TIMEOUT_MS=3000000`. En Windows, configuración manual (el script automático no funciona). [Guía](https://docs.z.ai/devpack/tool/claude) | La guía pide un plan de pago. La lista de precios muestra 3 modelos GLM a 0; NO se comprobó que valgan aquí. |
| MiniMax | `https://api.minimax.io/anthropic` | `MiniMax-M3.1-Flash-Preview[1m]`; las páginas discrepan en el nombre. [Guía](https://platform.minimax.io/docs/token-plan/claude-code.md) | Pide suscripción. |
| Qwen (Alibaba) | `https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic` | `qwen3.7-max`, `qwen3.6-flash`. [Guía](https://www.alibabacloud.com/help/en/model-studio/claude-code) | 1 M de tokens por modelo durante 90 días, solo región Singapur, no con claves de Coding Plan. No se comprobó que cubra este endpoint. |
| Vercel AI Gateway | `https://ai-gateway.vercel.sh/claude-code` | `npx vercel@latest ai-gateway setup --agent claude-code`. [Guía](https://vercel.com/docs/ai-gateway/coding-agents/claude-code) | Crédito mensual pequeño, cantidad no publicada. |

Sin endpoint propio (hace falta proxy): Groq, Cerebras, Google Gemini (VERIFICADO: devuelven 404 en `/v1/messages`). Mistral y xAI: ruta existe pero sin documentación (NO VERIFICABLE).
Las recetas de Kimi, Z.ai, MiniMax y Qwen solo las documenta el propio proveedor (AUTOINFORMADO).

**Elegir modelo por agente (importante para tus hooks).** VERIFICADO en [sub-agents](https://code.claude.com/docs/en/sub-agents): el modelo de un subagente se decide así, en este orden: parámetro `model` de la llamada, campo `model` del agente, `CLAUDE_CODE_SUBAGENT_MODEL`, modelo principal. Ese parámetro solo admite 4 alias: opus, sonnet, haiku, fable (VERIFICADO en la versión 2.1.303). Por eso hay que apuntar los cuatro (`ANTHROPIC_DEFAULT_OPUS/SONNET/HAIKU/FABLE_MODEL`) a modelos gratis; si no, un agente «opus» podría pedir el modelo Claude real y cobrarse (SUPUESTO, no probado).

## 4. Qué dice Anthropic

- VERIFICADO: «no respalda, mantiene ni audita» gateways de terceros y «no soporta enrutar Claude Code a modelos que no son Claude por ningún gateway». Funciona técnicamente, sin soporte. [Fuente](https://code.claude.com/docs/en/llm-gateway)
- VERIFICADO: los términos no prohíben usar tus propias claves de otro proveedor. Sí prohíben ofrecer el login de tu suscripción a terceros y revender acceso. Sigue rigiendo la política de uso. [Fuente](https://code.claude.com/docs/en/legal-and-compliance)
- **Peligro con tu cuenta (VERIFICADO):** si solo pones `ANTHROPIC_BASE_URL`, tu sesión de claude.ai sigue siendo la credencial activa y se envía al proxy o servidor de terceros, con tus límites y tu facturación. Hay que fijar siempre `ANTHROPIC_AUTH_TOKEN` (o hacer `/logout`) y comprobar con `/status`. [Fuente](https://code.claude.com/docs/en/llm-gateway-connect)
- Un `env` antiguo en settings.json pisa lo que pongas en la terminal (REPORTADO por la guía de Kimi).

## 5. Qué se pierde y fallos típicos

**Se pierde** con una credencial de pasarela (VERIFICADO, [feature-availability](https://code.claude.com/docs/en/feature-availability)): extensión de Chrome, computer use, Artifacts, `/schedule`, sesiones en la nube y móvil, Remote Control, dictado por voz, Ultrareview. También: caché de prompts (más coste), búsqueda web de Anthropic (se usa un MCP; DeepSeek ofrece la suya, gratis hasta el 1-nov-2026 y luego 0,75 USD por 1.000), y las herramientas de tareas salvo `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`.

**Fallos típicos de los gratis:**
- **429 (demasiadas peticiones).** OpenRouter: 50 al día sin compra previa; una sesión de agentes las gasta en minutos (REPORTADO/SUPUESTO). Medido hoy: `gemma-4-31b-it:free` dio 429 y `inkling-small:free` dio 403 (prueba C2 del router, 19:38; el router pasó a otro modelo). Si el servidor pide esperar más de 60 s, Claude Code se rinde y te muestra el error.
- **Catálogo que cambia.** Dos modelos `laguna` caducan el 2026-10-31. Un informe cita 4 modelos gratis que desaparecieron en 9 días (REPORTADO). El panel debe leer la lista en vivo.
- **Tamaño de la petición (MEDIDO hoy).** Con tu configuración completa (304 herramientas) Claude Code manda unos 177.000 tokens por petición; sin MCP, unos 36.000; con el perfil ligero (10 herramientas, sin skills ni memoria), unos 10.800. Un modelo gratis no admite la completa. (Referencia externa: HarnessTax midió 27.011 tokens de media con Claude Code 2.1.224 y 23 herramientas; Pi, solo 1.972. [Datos](https://harnesstax.github.io/data/charts/system-agent-context-swe.06f521bdb1.json))
- **Ventana de contexto.** Para modelos desconocidos Claude Code supone 200K. La compactación automática no baja de 100K: con un modelo de menos, solo `/compact` manual. Poner `CLAUDE_CODE_MAX_OUTPUT_TOKENS`.
- **Errores 400 por campos nuevos** (thinking adaptativo, `context_management`). Remedio: `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1`. Claude Code no reintenta los de herramientas.
- **Herramientas mal llamadas.** Modelos `:free` por un traductor emitieron texto crudo en vez de llamar a la herramienta (REPORTADO, issue 1107 abierto); DeepSeek y Kimi en modo pensamiento fallan en el 2.º turno con CCR (REPORTADO, issue 1378 abierto). MEDIDO hoy: `nemotron-3-super-120b-a12b:free` sí hizo una llamada correcta (`tool_use`), y en el sondeo del router de las 19:41 también `nemotron-3-ultra-550b-a55b:free`, `nemotron-3.5-super-vl:free`, `nemotron-3-nano-omni-30b-a3b-reasoning:free` y `north-mini-code:free`. En Ollama Cloud, `gpt-oss:20b` contestó sin llamar a la herramienta.
- **Calidad.** No hay medición seria con modelos `:free` actuales. Con Kimi K3 de pago HarnessTax midió 76,7 % en SWE-bench Lite (intervalo 62,2-88,9; muestra pequeña). No sirve para modelos gratis.
- **Privacidad.** OpenRouter gratis, Ollama Cloud y NVIDIA «de prueba» pueden registrar o entrenar con tus prompts; Gemini gratis entrena con ellos (VERIFICADO en la web de precios). No envíes claves ni código sensible a ninguno.

## 6. Plan B sin tocar Claude Code

| Herramienta | Qué da gratis | Cuánto al día | Estado |
|---|---|---|---|
| [opencode](https://github.com/anomalyco/opencode) (ya instalado, v1.2.27; última 1.19.3) | Modelos `-free` de Zen (MEDIDO hoy: solo funcionan dentro de opencode) y OpenRouter `:free` con tu clave | Zen: sin tope publicado (VERIFICADO). Pueden usar tus datos; los de NVIDIA, solo de prueba. Algunos solo por tiempo limitado | USAR. Actualizar versión |
| Codex con ChatGPT gratis | Tu sesión Free (MEDIDO: sin clave de API) | Límites del plan Free no publicados (VERIFICADO). El CLI solo confirmado en Plus; tú ya tienes sesión | PIEZA |
| [freebuff](https://github.com/CodebuffAI/freebuff) (instalado v0.2.29) | Modelos gratis financiados con anuncios | ~5 h/día, 4 con VPN (AUTOINFORMADO). Si pide login: no aclarado | PIEZA |
| [Kilo CLI](https://github.com/Kilo-Org/kilocode) | Modelos gratis sin login | 200 peticiones/hora por IP (VERIFICADO). Puede registrar prompts | PIEZA |
| Gemini CLI | Nada: para el plan gratis fue sustituido por Antigravity CLI el 18-06-2026 (VERIFICADO, README oficial de google-gemini/gemini-cli). La cuota gratis de Antigravity CLI no tiene cifra oficial | 0 | IGNORAR |
| [Qwen Code](https://github.com/QwenLM/qwen-code) | Nada propio: el login gratis acabó el 2026-04-15 (VERIFICADO) | 0. Sirve como cliente con OpenRouter | PIEZA |

Los clientes pequeños (opencode, Pi) mandan ~10 veces menos contexto inicial que Claude Code (HarnessTax, REPORTADO): encajan mejor con los límites por minuto. Aider y Roo Code están parados o archivados: IGNORAR.

## 7. Lo que NO se verificó

- Ninguna pasarela se probó en ejecución; todo es lectura de README, documentos y problemas abiertos.
- Si el alias opus/sonnet/haiku de CCR y LiteLLM llega bien a un modelo gratis (en Bifrost sí está documentado).
- Si el `/model` de Claude Code acepta los ids de OpenRouter con prefijo `anthropic/`.
- Que cambiar el servidor en caliente funcione en Claude Code; el «sin reiniciar» de cc-switch es AUTOINFORMADO.
- Los 3 modelos GLM gratis de Z.ai y la cuota de Alibaba por el endpoint Anthropic.
- La cuota gratis de Antigravity CLI (no hay cifra oficial) y los límites del plan Free de Codex.
- Los límites diarios de NVIDIA NIM (unas 40/min según la comunidad, no oficial). Groq: su tope de 8K tokens/min haría imposible Claude Code completo (plan exacto no verificable).
- Si Freebuff CLI funciona en Windows nativo.
- La calidad de cualquier modelo gratis dentro de Claude Code: sin medidas independientes.
- Informes de seguridad de CCR y Bifrost: la búsqueda no halló avisos, pero estuvo limitada por límites de la API.
