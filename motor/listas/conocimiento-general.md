# Inteligencia general

**Para qué sirve:** La nota media para elegir un modelo para todo cuando no sabes qué tarea viene: junta razonamiento, conocimiento, programación y uso de herramientas en un solo número de 0 a 100.

Datos del 18-10-2026 · Anthropic como referencia: Claude Opus 5.5 (Max): 57,6 puntos, el mejor de toda la tabla.

| Puesto | Modelo | Nota | Dónde es gratis hoy |
|---|---|---|---|
| 1 | Muse Wonder Full (Meta) | 55,8 puntos | Sin vía conocida |
| 2 | GPT-6 Astra (OpenAI) | 52,7 puntos | De pago (OpenRouter) |
| 3 | GLM-5.3-Flash (Z.ai) | 41,8 puntos | Solo dentro de opencode (`glm-5.3-flash-free`) |
| 4 | DeepSeek V4.1 Flash (DeepSeek) | 39,5 puntos | Solo dentro de opencode (`deepseek-v4.1-flash-free`) |
| 5 | GPT-6 Luna (OpenAI) | 38,1 puntos | Solo en la app Codex (tu ChatGPT Free) |
| 6 | Beam 1.0 (Reflection AI) | 30,3 puntos | Ollama Cloud (`beam`) |
| 7 | Nemotron 3.5 Super VL (NVIDIA) | 26,5 puntos | OpenRouter (`nvidia/nemotron-3.5-super-vl:free`) |
| 8 | Inkling Small (Thinking Machines) | 25,7 puntos | No por el router: OpenRouter solo desde apps de su lista |
| 9 | Inkling (Thinking Machines) | 25,0 puntos | No por el router: OpenRouter solo desde apps de su lista |
| 10 | Nemotron 3 Ultra 550B (NVIDIA) | 22,9 puntos | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) · Ollama Cloud (`nemotron-3-ultra`) |
| 11 | Gemma 4 31B (Google) | 14,7 puntos | OpenRouter (`google/gemma-4-31b-it:free`) · Ollama Cloud (`gemma4:31b`) |
| 12 | gpt-oss 120B (OpenAI) | 11,6 puntos | Ollama Cloud (`gpt-oss:120b`) |

## Cómo leerla

- Es el número que mejor resume un modelo. Opus 5.5 saca 57,6 puntos; el mejor gratis con tus claves, Beam, saca 30,3 puntos.
- Los gratis dentro de opencode (GLM-5.3-Flash, DeepSeek V4.1 Flash) y GPT-6 Luna en Codex están bastante más arriba que los de OpenRouter y Ollama.
- Supuesto, no medido aquí: en tareas fáciles (resumir, renombrar, preguntas cortas) la distancia importa poco; en lo difícil, la distancia con Opus es grande.

## Qué se dejó fuera y por qué

Lista centrada en lo que puedes usar gratis, con los dos mejores como referencia (los 12 mejores están en la lista 'clase-opus'). No entran notas que AA marca como estimadas. Fuera de la lista: Gemini 4 Argon 52,6 puntos (de pago); MiMo-V2.6-Flash 37,9 puntos (gratis solo en opencode); Gemini 3.8 Flash 40,9 puntos (gratis con clave de Google que no tienes); gratis con tus claves: Nemotron 3.5 Lightning 12,9 puntos, gpt-oss 20B 9,0 puntos, North Mini Code 9,9 puntos; Gemma 4 26B 16,7 puntos es estimada por AA. Mistral (mejor: Mistral Large 4 Preview 38,4 puntos) y Llama (mejor: Llama 4 Maverick 9,3 puntos) quedan lejos.

## Notas por modelo

- **Muse Wonder Full:** Para ti hoy: no lo puedes usar (no está en OpenRouter y no se encontró otra vía). En OpenRouter solo está 'Muse Wonder' (sin Full), de pago. AA lo midió con esfuerzo Max.
- **GPT-6 Astra:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 10 / 50 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. La vía gratis de Codex que se encontró es para GPT-6 Luna, no para este. AA lo midió con esfuerzo Max.
- **GLM-5.3-Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: glm-5.3-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,048 / 0,2 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402 (de pago).
- **DeepSeek V4.1 Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: deepseek-v4.1-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,06 / 0,12 USD por millón de tokens (entrada / salida). Es de la familia DeepSeek, que nombraste. En Ollama Cloud gratis da 402 (de pago). AA lo midió con esfuerzo Max.
- **GPT-6 Luna:** Para ti hoy: gratis solo dentro de la app Codex con tu ChatGPT Free; por API, de pago. Sin clave de API, así que el router no puede usarlo; según la doc está 'sujeto a despliegue' y no hay cifras de uso. Precio en OpenRouter: 0,1 / 0,5 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. No se sabe qué nivel de esfuerzo da Codex Free; con esfuerzo Low su índice de AA baja a 21,5. AA lo midió con esfuerzo Max.
- **Beam 1.0:** Para ti hoy: gratis con tus claves. Vías: Ollama Cloud beam. Se da por hecho que el 'beam' de Ollama Cloud es este Beam 1.0 (SUPUESTO: Ollama no publica la versión).
- **Nemotron 3.5 Super VL:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3.5-super-vl:free. Ve imágenes. En OpenRouter gratis admite 1.000.000 tokens de contexto.
- **Inkling Small:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto.
- **Inkling:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto. AA lo midió con esfuerzo Xhigh.
- **Nemotron 3 Ultra 550B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3-ultra-550b-a55b:free · Ollama Cloud nemotron-3-ultra. También gratis dentro de opencode (nemotron-3-ultra-free). En OpenRouter gratis admite hasta 1.000.000 tokens de contexto.
- **Gemma 4 31B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter google/gemma-4-31b-it:free · Ollama Cloud gemma4:31b. Es de Google pero no es Gemini: es su modelo abierto pequeño.
- **gpt-oss 120B:** Para ti hoy: gratis con tus claves. Vías: Ollama Cloud gpt-oss:120b. Es de la familia GPT (ChatGPT), que nombraste. Es el modelo abierto de OpenAI, no el ChatGPT de la web. AA lo midió con esfuerzo High.

## Fuente

- Prueba: Artificial Analysis Intelligence Index (índice compuesto de 0 a 100 hecho con varias pruebas de AA; versión vigente el 18-10-2026)
- Enlace: https://artificialanalysis.ai/leaderboards/models
- Fecha del dato: 2026-10-18
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
