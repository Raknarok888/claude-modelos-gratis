# Qué claves tienes y cuáles te faltan

Fecha: 2026-10-18. Texto para personas, sin jerga. Los datos salen de la investigación del mismo día y de pruebas hechas con tus claves.

## Conclusión

- Ya puedes usar modelos gratis con lo que tienes: OpenRouter (16 modelos :free más su router openrouter/free), Ollama Cloud (7 modelos) y, solo dentro de opencode, los modelos -free de Zen.
- Los modelos de DeepSeek, Kimi, GLM, Grok y MiniMax en su versión fuerte NO son gratis en ningún sitio con prueba. Si quieres uno de verdad potente, es de pago (lista más abajo).
- Ninguna clave que te falta merece la etiqueta "valor alto": las capas gratis reales tienen pocas peticiones al día o no se pudieron confirmar. Las que más compensan: Google AI Studio, SambaNova y Mistral (modo Free).
- Aviso importante: casi todos los modelos gratis pueden guardar o usar lo que les envías para entrenar. No les mandes claves, tokens ni datos de tus cuentas.

Siguiente acción: crea la clave de Google AI Studio (2 minutos, sin tarjeta) y guárdala tú en una variable de entorno; no la pegues en el chat.

## 1. Lo que ya tienes

### OpenRouter
- Cómo lo tienes: variable OPENROUTER_API_KEY
- Qué te da gratis: 16 modelos :free a 0 USD hoy más el router openrouter/free, 17 en total (Nemotron 3 Ultra/Super, Gemma 4, Laguna, North Mini Code y más); todos con herramientas salvo Nemotron 3.5 Content Safety. Límite: 20 peticiones/min y 50/día (1000/día si compras 10 créditos; sube ya desde 9).
- Ojo: Acepta formato Anthropic en https://openrouter.ai/api/v1/messages (probado 18-10). Nemotron 3 Super respondió y llamó a una herramienta bien; Gemma 4 31B dio 429 temporal. En el sondeo del router de las 19:41 también llamaron bien a la herramienta Nemotron 3 Ultra, 3.5 Super VL, 3 Nano Omni y North Mini Code; Inkling Small dio 403 a las 19:38 en una prueba del router. Los gratis pueden registrar tus prompts: no envíes claves ni secretos. Con 50/día un agente se agota en minutos.

### Ollama Cloud
- Cómo lo tienes: clave de Ollama (plan gratis)
- Qué te da gratis: 7 modelos responden en el plan gratis: beam, gpt-oss:120b, gpt-oss:20b, nemotron-3-nano:30b, nemotron-3-super, nemotron-3-ultra, gemma4:31b. Uso inicial mensual, 1 petición a la vez, sin cifra publicada.
- Ojo: Endpoints https://ollama.com/v1/messages (formato Anthropic) y /v1/chat/completions, probados 18-10. Dan 402 (de pago; Pro 20 USD/mes): deepseek-v4.1-flash, deepseek-v4-pro:0813, glm-5.2, glm-5.3, glm-5.3-flash, kimi-k2.6, kimi-k2.7-code, kimi-k3, minimax-m2.7, minimax-m3, mistral-large-3:675b, muse-spark-open. mistral-large-4 aún no disponible (403); kimi-k2.5 retirado (410). Puede registrar prompts.

### ChatGPT Free en Codex
- Cómo lo tienes: sesión de ChatGPT plan Free (sin clave de API; OPENAI_API_KEY vacía)
- Qué te da gratis: Codex incluido en plan Free con GPT-6 Luna, 'sujeto a despliegue', en la app de escritorio. Sin cifras de uso publicadas.
- Ojo: No tiene API: sirve para uso a mano, no para el panel ni para el router. GPT-6.1 Sol solo con Plus o superior.

### OpenCode Zen (modelos -free)
- Cómo lo tienes: clave de OpenCode Zen, válida solo dentro de la CLI opencode
- Qué te da gratis: 10 modelos -free comprobados el 18-10, que fuera de opencode dan 403 (beam, big-pickle, deepseek-v4.1-flash, glm-5.3-flash, longcat-2.5-preview, mimo-v2.6-flash, nemotron-3-ultra, nemotron-3.5-lightning, nemotron-3.5-super-vl, space-bunny). Gratis 'por tiempo limitado', sin límites publicados.
- Ojo: Fuera de opencode devuelven 403: no se imita al cliente. Se usan con la CLI opencode ya instalada (v1.2.27; la versión actual es 1.19.3). Los modelos de pago de Zen necesitan saldo y no se conoce el tuyo. La lista pública de Zen (https://opencode.ai/zen/v1/models) del 18-10 trae 10 gratis: jev-1.13-free sí sale y nemotron-3-ultra-free no.

## 2. Lo que te falta (de más a menos útil para ti)

"No confirmado" significa que la página oficial no lo dice. "Verificado" quiere decir que se leyó la fuente oficial el 2026-10-18; "reportado" que viene de foros, blogs o directorios.

### 1. Google AI Studio (Gemini API)  (valor para ti: medio)
- Por qué: Modelos fuertes y sin tarjeta, pero 20 peticiones/día reportadas, tus datos se usan para mejorar Google y no se confirmó teléfono ni región.
- Cómo conseguir la clave: 1) Entra en Google AI Studio con tu cuenta de Google. 2) Crea una clave de API. 3) Cópiala en una variable de entorno (la guarda el usuario, nunca en el chat).
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. La doc oficial (actualizada 2026-10-15) no da cifras por modelo. REPORTADO por un usuario en el foro oficial: 3.8 Flash = 20 peticiones/día; Flash-Lite = 500 peticiones/día. Reinicio a medianoche del Pacífico, límites por proyecto.
- Modelos: gemini-2.5-pro (el más fuerte con capa gratis en la tabla de precios; cuota usable sin confirmar); gemini-3.8-flash (rápido y capaz; solo 20 peticiones/día reportadas); gemini-3.5-flash-lite (barato para tareas simples; 500/día reportadas)
- Entrena con tus datos: si.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://ai.google.dev/gemini-api/docs/pricing. Estado: VERIFICADO.

### 2. SambaNova Cloud  (valor para ti: medio)
- Por qué: Única capa gratis rápida con endpoint Anthropic nativo verificado en docs; el tope de 20 peticiones al día limita a tareas puntuales.
- Cómo conseguir la clave: 1) Crea cuenta en SambaNova Cloud. 2) Sin vincular método de pago queda en el nivel gratis. 3) Crea la clave de API.
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. 20 peticiones/min, 20 peticiones/día y 200.000 tokens/día por modelo (2026-10-18). Con tarjeta: 60/min y 12.000/día.
- Modelos: DeepSeek-V3.1 (modelo fuerte de código y razonamiento); gpt-oss-120b (generalista con herramientas); Meta-Llama-3.3-70B-Instruct (generalista); gemma-4-31B-it (vista previa); DeepSeek-V3.2 (vista previa)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: https://api.sambanova.ai/v1 (POST /v1/messages, con tool_use y thinking; docs.sambanova.ai/docs/en/features/anthropic-compatibility)
- Fuente (consultada el 2026-10-18): https://docs.sambanova.ai/docs/en/models/rate-limits. Estado: VERIFICADO.

### 3. Mistral (Studio, modo Free)  (valor para ti: medio)
- Por qué: Modelos de un laboratorio de primera, sin tarjeta; límites sin cifra oficial y puede usar tus datos para mejorar sus modelos salvo que lo desactives en Admin > Privacy ('Anonymous improvement data', artículo del 03-09-2026: https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training).
- Cómo conseguir la clave: 1) Crea cuenta en Mistral Studio (console.mistral.ai). 2) La API viene activada en modo Free, sin tarjeta. 3) Crea la clave en API Keys (solo se ve una vez).
- Tarjeta: no. Teléfono: no confirmado (la página del antiguo plan Experiment, que lo pedía, da 404). Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. La doc oficial no da cifras: dice 'limited usage and rate limits' y que los límites se ven en Admin > Limits. Las cifras de blogs (~1 petición/s, ~500K tokens/min, ~1.000M tokens/mes) eran del antiguo plan Experiment y no están confirmadas.
- Modelos: mistral-large-4-0 (su modelo grande); mistral-medium-3-5 (intermedio)
- Entrena con tus datos: si (se puede desactivar).
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://docs.mistral.ai/getting-started/quickstarts/studio/activate-and-generate-api-key. Estado: REPORTADO.

### 4. Requesty  (valor para ti: medio)
- Por qué: Mismos modelos que ya tienes en OpenRouter, pero con 200 peticiones/día extra y endpoint Anthropic; sirve de respaldo.
- Cómo conseguir la clave: 1) Crea cuenta en app.requesty.ai. 2) Abre API Keys y crea una clave. 3) Usa ANTHROPIC_BASE_URL=https://router.requesty.ai.
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. Organización nueva: 20 peticiones/min y 200 peticiones/día compartidas entre TODOS los modelos gratis; pagando: 60/min y 1.000/día. 'Gratis por ahora'; la doc no dice si exige tarjeta.
- Modelos: nvidia/nemotron-3-ultra-550b-a55b (el más grande de sus 13 gratis); nvidia/nemotron-3-super-120b-a12b (generalista); google/gemma-4-31b-it (generalista)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: https://router.requesty.ai (mensajes en /v1/messages; docs.requesty.ai/integrations/claude-code)
- Fuente (consultada el 2026-10-18): https://docs.requesty.ai/features/free-models. Estado: VERIFICADO.

### 5. NVIDIA NIM (build.nvidia.com)  (valor para ti: medio)
- Por qué: Podría ser la vía gratis a Kimi, GLM y DeepSeek; pero los foros hablan de teléfono obligatorio y los límites no son oficiales.
- Cómo conseguir la clave: 1) Crea cuenta en el NVIDIA Developer Program (gratis). 2) En Settings > API Keys genera la clave. 3) Usa https://integrate.api.nvidia.com/v1.
- Tarjeta: no. Teléfono: sí. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. ~40 peticiones/min por cuenta y tope de ~1.000 créditos (REPORTADO por foros, no oficial); uso solo de prueba. El catálogo público tiene 81 modelos, pero que cada uno sea gratis no está verificado.
- Modelos: moonshotai/kimi-k2.6 (Kimi en catálogo; gratis sin verificar); z-ai/glm-5.3 (GLM en catálogo; gratis sin verificar); deepseek-ai/deepseek-v4.1-flash (DeepSeek Flash; gratis sin verificar); nvidia/nemotron-3-ultra-550b-a55b (el mayor de NVIDIA)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://build.nvidia.com. Estado: REPORTADO.

### 6. Groq  (valor para ti: bajo)
- Por qué: Si el límite gratis se parece a 8.000 tokens/min, una petición de unos 10.000 tokens de entrada no cabe; MiniMax y Muse Spark en Groq son Enterprise (no gratis).
- Cómo conseguir la clave: 1) Crea cuenta en console.groq.com. 2) Crea la clave de API. 3) Mira tus límites gratis en console.groq.com/settings/limits.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. La página pública solo da el plan Developer (gpt-oss-120b: 30 peticiones/min, 1.000/día, 8.000 tokens/min, 200.000 tokens/día); la cifra gratis solo se ve dentro de la consola.
- Modelos: openai/gpt-oss-120b (generalista con herramientas); openai/gpt-oss-20b (pequeño y rápido); qwen/qwen3.8-27b (vista previa); llama-3.3-70b-versatile (generalista)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://console.groq.com/docs/rate-limits. Estado: REPORTADO.

### 7. Kilo Code Gateway  (valor para ti: bajo)
- Por qué: Casi los mismos modelos que OpenRouter; todos los gratis pueden entrenar con tus prompts.
- Cómo conseguir la clave: 1) Sin registro, acceso anónimo a los modelos gratis (la doc no confirma que el chat funcione sin clave). 2) Si pide clave, crea cuenta en kilo.ai. 3) Usa https://ai-gateway.kilo.ai/api/v1.
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. Anónimo: 200 peticiones/hora por IP. Autenticado: sin cifra encontrada. 17 modelos marcados gratis.
- Modelos: kilo-auto/free (elige solo un modelo gratis); reflection/beam-free (Beam); nvidia/nemotron-3-ultra-550b-a55b:free (Nemotron 3 Ultra)
- Entrena con tus datos: si.
- Endpoint formato Anthropic: https://api.kilo.ai/api/gateway (responde en /v1/messages; model_not_found con un modelo falso)
- Fuente (consultada el 2026-10-18): https://kilo.ai/docs/gateway/models-and-providers. Estado: VERIFICADO.

### 8. Z.ai / Zhipu (GLM)  (valor para ti: bajo)
- Por qué: Lo gratis son modelos de la serie 4.x, no la frontera GLM-5.3, y el endpoint Anthropic exige plan de pago.
- Cómo conseguir la clave: 1) Crea cuenta en z.ai/model-api. 2) Crea una clave Standard API. 3) La guía dice añadir fondos si hace falta.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. Marcados Free: GLM-4.7-Flash, GLM-4.5-Flash y GLM-4.6V-Flash; límites numéricos no encontrados. GLM-5.3 es de pago (1,4 USD entrada / 4,4 USD salida por millón).
- Modelos: glm-4.7-flash (GLM viejo (serie 4.x) gratis); glm-4.5-flash (GLM viejo gratis); glm-4.6v-flash (con visión, gratis)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: https://api.z.ai/api/anthropic (documentado solo para el plan de pago GLM Coding Plan)
- Fuente (consultada el 2026-10-18): https://docs.z.ai/guides/overview/pricing. Estado: VERIFICADO.

### 9. Cloudflare Workers AI  (valor para ti: bajo)
- Por qué: 10.000 Neurons al día alcanzan para muy pocas peticiones con modelos grandes (supuesto) y los modelos fuertes son de pago.
- Cómo conseguir la clave: 1) Crea cuenta en Cloudflare (plan Workers Free). 2) Crea un token de API. 3) Anota el ID de tu cuenta.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. 10.000 Neurons/día gratis (reinicio 00:00 UTC); generación de texto 300 peticiones/min. Kimi k2.6/k2.7-code y GLM 5.x exigen plan de pago (no están en la capa gratis).
- Modelos: @cf/ (ids con prefijo @cf/; cuáles son gratis no se pudo confirmar) (modelos abiertos varios)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://developers.cloudflare.com/workers-ai/platform/pricing/. Estado: VERIFICADO.

### 10. Alibaba Qwen (Model Studio)  (valor para ti: bajo)
- Por qué: Crédito de prueba de 90 días, no gratis permanente; al agotarse piden verificación de identidad y fondos.
- Cómo conseguir la clave: 1) Activa Model Studio con una cuenta Alibaba Cloud. 2) Reclama la cuota de bienvenida (solo cuentas nuevas). 3) Crea la clave de API.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: credito prueba. Unos 1.000.000 tokens por modelo elegible durante 90 días, solo cuentas nuevas; la página se contradice sobre región (Pekín o Singapur). El Qwen OAuth gratis de Qwen Code se cerró el 2026-04-15.
- Modelos: qwen3.8-flash (rápido, 1M de contexto); qwen3.8-max-0902 (el grande)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://help.aliyun.com/en/model-studio/new-free-quota. Estado: REPORTADO.

### 11. Cerebras  (valor para ti: bajo)
- Por qué: Exige tarjeta, caduca a los 30 días y solo tiene 2 modelos.
- Cómo conseguir la clave: 1) Crea cuenta en Cerebras Cloud. 2) Añade un método de pago válido (sin cobro automático) para activar el crédito. 3) Crea la clave de API.
- Tarjeta: sí. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: solo con tarjeta. Crédito de 5 USD que caduca a los 30 días; 5 peticiones/min, 30K tokens/min, 1M tokens/hora y 1M/día; contexto recortado a 65.000. Luego se corta hasta comprar créditos.
- Modelos: gpt-oss-120b (muy rápido (~3.000 tokens/s autoinformado)); qwen-3.8-27b (rápido)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://inference-docs.cerebras.ai/support/rate-limits. Estado: VERIFICADO.

### 12. Cohere (clave Trial)  (valor para ti: bajo)
- Por qué: 1.000 llamadas al mes no dan ni para un día de agente (y North Mini Code ya está gratis en OpenRouter).
- Cómo conseguir la clave: 1) Crea cuenta en dashboard.cohere.com. 2) Copia la clave Trial. 3) No hace falta tarjeta.
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. Trial: 1.000 llamadas a la API al mes en total; chat 20 peticiones/min. Uso comercial no aclarado.
- Modelos: north-mini-code (código); command-a-plus (generalista)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://docs.cohere.com/docs/rate-limits. Estado: VERIFICADO.

### 13. Vercel AI Gateway  (valor para ti: bajo)
- Por qué: No se sabe el importe ni los modelos; la página enlaza una guía para Claude Code que no se leyó.
- Cómo conseguir la clave: 1) Crea cuenta en Vercel (equipo). 2) Activa AI Gateway. 3) Crea la clave; el crédito gratis mensual se aplica desde la primera petición.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: credito prueba. Crédito gratis mensual solo para un subconjunto de modelos; importe no publicado; 429 al pasarse. Si compras créditos, el crédito mensual gratis deja de aplicar.
- Modelos: (lista del nivel gratis sin abrir) (subconjunto de modelos)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://vercel.com/docs/ai-gateway/pricing. Estado: VERIFICADO.

### 14. LLM7.io  (valor para ti: bajo)
- Por qué: Pasarela de terceros sin política de datos que revende modelos; no usar con código ni claves.
- Cómo conseguir la clave: 1) Según directorios de terceros, sin registro (límite base) o token gratis por email en token.llm7.io. 2) Las páginas oficiales salen casi vacías. 3) Endpoint https://api.llm7.io/v1.
- Tarjeta: no. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: permanente con limites. REPORTADO por directorios (no oficial): 30 peticiones/min sin token y 120/min con token; 5M tokens/día con token. La API pública no marca cuáles son gratis.
- Modelos: DeepSeek-V4-Flash-0731 (probablemente gratis); GLM-5.3-Flash (probablemente gratis); nemotron-3-nano:30b (probablemente gratis)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://llm7.io. Estado: REPORTADO.

### 15. Scaleway Generative APIs  (valor para ti: bajo)
- Por qué: 1M de tokens se gasta en pocas sesiones de Claude Code.
- Cómo conseguir la clave: 1) Crea cuenta en Scaleway. 2) Crea una clave IAM. 3) Tarjeta e identidad no se pudieron confirmar.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: credito prueba. 1.000.000 de tokens gratis en total (entrada y salida, todos los modelos) y 60 min de transcripción; luego se factura. Servidores en París (UE).
- Modelos: (lista de modelos sin abrir) (varios)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://www.scaleway.com/en/docs/generative-apis/faq.md. Estado: VERIFICADO.

### 16. ByteDance Doubao/Seed (BytePlus ModelArk)  (valor para ti: bajo)
- Por qué: Solo marketing del vendedor, sin verificar.
- Cómo conseguir la clave: 1) Cuenta internacional en BytePlus ModelArk (la ruta china exige móvil e identidad chinos). 2) Crea la clave. 3) Reclama los tokens de prueba.
- Tarjeta: no confirmado. Teléfono: no confirmado. Desde EE. UU.: desconocido.
- Qué es gratis: credito prueba. Publicidad del propio BytePlus: 500.000 tokens gratis, sin fechas ni reglas.
- Modelos: seed-2.0-code (código); seed-2-1-turbo (rápido)
- Entrena con tus datos: desconocido.
- Endpoint formato Anthropic: no encontrado
- Fuente (consultada el 2026-10-18): https://www.byteplus.com/en/topic/539809. Estado: REPORTADO.

## 3. De pago, sin gratis real

- **DeepSeek**: Fuera de hora punta, por millón de tokens (entrada sin caché / salida): Flash 0,15 / 0,60 USD; Pro 0,66 / 1,98 USD. En hora punta (01-04 y 06-10 UTC, L-V) el doble. Sin crédito gratis listado; hay que recargar saldo. Endpoint Anthropic nativo: https://api.deepseek.com/anthropic. Modelos: deepseek-flash, deepseek-v4-pro. Fuente: https://api-docs.deepseek.com/quick_start/pricing
- **Moonshot / Kimi**: Por millón de tokens (entrada / salida): K3 3,00 / 15,00 USD; K2.7-code y K2.6 0,95 / 4,00 USD. El bono de 15 RMB es solo con móvil de China continental (3 meses); el bono de 2 USD con email no está confirmado. Modelos: kimi-k3, kimi-k2.7-code, kimi-k2.6. Fuente: https://platform.kimi.ai/docs/pricing/chat
- **xAI (Grok)**: Por millón de tokens, prompts de menos de 200K (entrada / salida): grok-4.7 2,00 / 6,00; grok-4.3 1,25 / 2,50; grok-build-0.1 1,00 / 2,00 USD; por encima de 200K se dobla. La doc oficial no menciona créditos gratis (los blogs se contradicen). Modelos: grok-4.7, grok-4.3, grok-build-0.1. Fuente: https://docs.x.ai/docs/models
- **Z.ai GLM-5.3**: GLM-5.3: 1,4 USD entrada / 4,4 USD salida por millón de tokens. El endpoint Anthropic exige el GLM Coding Plan de pago. Modelos: glm-5.3, glm-5.3-flash. Fuente: https://docs.z.ai/guides/overview/pricing
- **MiniMax**: Sin cuota gratis documentada; cifra de precio no recogida en esta investigación (consulta la URL). Exige recarga. Modelos: MiniMax-M3, MiniMax-M2.7. Fuente: https://platform.minimax.io/docs/guides/pricing-paygo
- **OpenAI (API)**: Pago por uso, sin cuota gratis en la API. Tu acceso gratis es solo Codex con login de ChatGPT Free (sin clave). Modelos: gpt-6.1-sol, gpt-6-luna. Fuente: https://developers.openai.com/api/docs/pricing
- **Chutes**: Por millón de tokens (entrada / salida): Kimi-K3 1,85 / 9,50; DeepSeek-V3.2 1,00 / 1,00; Qwen3-32B 0,104 / 0,416 USD. Planes de 10 USD/mes (Plus) y 20 USD/mes (Pro). Sin capa gratis. Modelos: Kimi-K3, DeepSeek-V3.2, Qwen3-32B. Fuente: https://chutes.ai/pricing
- **Fireworks AI**: Sin método de pago ni créditos: 10 peticiones/min por cuenta; créditos gratis no mencionados. Modelos: (varios). Fuente: https://docs.fireworks.ai/guides/quotas_usage/rate-limits
- **Hugging Face Inference Providers**: Usuarios gratis: 0 USD de créditos; PRO 2,00 USD al mes en créditos. Modelos: (varios). Fuente: https://huggingface.co/docs/inference-providers/pricing
- **Together AI**: Solo 2 modelos pequeños a precio 0; el resto de pago; sin créditos de bienvenida visibles. Modelos: Ternary Bonsai 27B (0 USD), Tev1 4B Experimental (salida gratis). Fuente: https://www.together.ai/pricing
- **Perplexity**: Pago por uso; su página de precios no menciona nada gratis. Modelos: sonar, perplexity/kimi-k3, perplexity/deepseek-v4-pro-0813. Fuente: https://docs.perplexity.ai/guides/pricing
- **GitHub Models**: Retirado por completo desde el 2026-07-30; ya no existe. Modelos: (retirado). Fuente: https://docs.github.com/en/github-models/prototyping-with-ai-models
- **Ollama Cloud (modelos fuera del plan gratis)**: Con tu clave gratis dan 402. Pro 20 USD/mes (60 USD de crédito, 3 peticiones a la vez); Max 100 USD/mes (300 USD de crédito, 10 a la vez). Modelos: kimi-k3, kimi-k2.7-code, kimi-k2.6, glm-5.3, glm-5.3-flash, glm-5.2, deepseek-v4.1-flash, deepseek-v4-pro:0813, minimax-m3, minimax-m2.7, mistral-large-3:675b, muse-spark-open. Fuente: https://ollama.com/pricing
- **Tencent Hunyuan, StepFun, Meta Llama API, Baidu ERNIE, Glama, Hyperbolic, Nebius**: No se halló acceso gratis con fuente primaria (Baidu: fuentes contradictorias; Hyperbolic y Nebius: sus páginas no mencionan capa gratis). No entran como gratis. Modelos: hy3, hy4-preview, step-5-preview, step-3.7-flash. Fuente: https://openrouter.ai/api/v1/models

## 4. Solo dentro de su propio programa

- **OpenCode Zen (modelos -free)**: con la CLI opencode ya instalada (v1.2.27; la actual es 1.19.3, conviene actualizar). Fuera de opencode dan 403. Modelos: beam-free, big-pickle, deepseek-v4.1-flash-free, glm-5.3-flash-free, longcat-2.5-preview-free, mimo-v2.6-flash-free, nemotron-3-ultra-free, nemotron-3.5-lightning-free, nemotron-3.5-super-vl-free, space-bunny-free.
- **Freebuff (Codebuff)**: con freebuff, ya instalado (v0.2.29). Gratis con anuncios de texto, unas 5 horas al día (4 con VPN) según su propia web; no se comprobó que pida login ni que el CLI funcione en Windows. Modelos: MiMo v2.6 Flash, GLM 5.3 Flash, DeepSeek V4.1 Flash, Solar Mini/Pro 4.
- **Codex con ChatGPT Free**: con tu sesión de ChatGPT Free en la app de escritorio de Codex; sin clave de API. Modelos: GPT-6 Luna.

Nota sobre las casillas: la tarjeta o el teléfono aparecen como "no confirmado" cuando la fuente oficial no los menciona.
