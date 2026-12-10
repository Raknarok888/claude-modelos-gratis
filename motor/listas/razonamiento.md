# Razonar y ciencia difícil

**Para qué sirve:** Para preguntas difíciles de ciencia, matemáticas o lógica, donde el modelo tiene que pensar varios pasos antes de responder.

Datos del 18-10-2026 · Anthropic como referencia: Claude Opus 5.5 (Max): 61,4 %, el mejor de toda la tabla.

| Puesto | Modelo | Nota | Dónde es gratis hoy |
|---|---|---|---|
| 1 | Gemini 4 Argon (Google) | 57,1 % | De pago (OpenRouter) |
| 2 | GPT-6 Astra (OpenAI) | 54,7 % | De pago (OpenRouter) |
| 3 | MiMo-V2.6-Pro (Xiaomi) | 49,4 % | De pago (OpenRouter) |
| 4 | Kimi K3 (Moonshot AI) | 46,9 % | De pago (OpenRouter) |
| 5 | GLM-5.3-Flash (Z.ai) | 39,9 % | Solo dentro de opencode (`glm-5.3-flash-free`) |
| 6 | DeepSeek V4.1 Flash (DeepSeek) | 39,2 % | Solo dentro de opencode (`deepseek-v4.1-flash-free`) |
| 7 | GPT-6 Luna (OpenAI) | 38,5 % | Solo en la app Codex (tu ChatGPT Free) |
| 8 | Beam 1.0 (Reflection AI) | 34,7 % | Ollama Cloud (`beam`) |
| 9 | Inkling Small (Thinking Machines) | 33,3 % | No por el router: OpenRouter solo desde apps de su lista |
| 10 | Inkling (Thinking Machines) | 31,9 % | No por el router: OpenRouter solo desde apps de su lista |
| 11 | Nemotron 3.5 Super VL (NVIDIA) | 30,7 % | OpenRouter (`nvidia/nemotron-3.5-super-vl:free`) |
| 12 | Nemotron 3 Ultra 550B (NVIDIA) | 28,4 % | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) · Ollama Cloud (`nemotron-3-ultra`) |

## Cómo leerla

- HLE son preguntas de nivel experto; casi nadie pasa del 60 %. Opus 5.5 es el mejor de toda la tabla.
- El mejor gratis con tus claves es Beam (en Ollama Cloud); Inkling Small e Inkling le siguen de cerca en OpenRouter.
- No le des peso a diferencias de 1-2 puntos (estas pruebas tienen margen de error y AA no lo publica en la tabla); fíjate en los saltos grandes.

## Qué se dejó fuera y por qué

Lista recortada: los mejores como referencia, los mejores abiertos de pago, los gratis dentro de opencode o Codex y los gratis con tus claves. Se eligió HLE y no GPQA Diamond porque GPQA ya está casi lleno (el primero saca 96,3 %) y Opus 5.5 no tiene nota en GPQA. Fuera de la lista, de pago: Muse Wonder Full 53,6 %, GPT-6.1 Sol 52,9 % y Muse Wonder 50,1 % (los tres, por encima del 3.º de esta lista), Muse Spark 1.3 48,7 %, Gemini 3.8 Flash 47,8 %, Gemini 3.1 Pro Preview 47,0 %, Step 5 Preview 46,5 % (abierto), Muse Spark Open 43,9 %, Grok 4.7 43,1 %, Qwen3.8 Max 43,1 %, GPT-5.6 Terra 42,9 %, GLM-5.3 42,3 %, DeepSeek V4 Pro 41,0 %; gratis: Gemma 4 31B 23,6 %, gpt-oss 120B 19,6 %.

## Notas por modelo

- **Gemini 4 Argon:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 2 / 10 USD por millón de tokens (entrada / salida). Es de la familia Gemini, que nombraste. La cuota gratis de Antigravity CLI no está verificada y no tienes clave de Google. AA lo midió con esfuerzo High.
- **GPT-6 Astra:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 10 / 50 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. La vía gratis de Codex que se encontró es para GPT-6 Luna, no para este. AA lo midió con esfuerzo Max.
- **MiMo-V2.6-Pro:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,435 / 0,87 USD por millón de tokens (entrada / salida). Pesos abiertos; licencia no confirmada.
- **Kimi K3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,249 / 11,936 USD por millón de tokens (entrada / salida). Es de la familia Kimi, que nombraste. En Ollama Cloud gratis da 402. Licencia propia con límites comerciales. AA lo midió con esfuerzo Max.
- **GLM-5.3-Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: glm-5.3-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,048 / 0,2 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402 (de pago).
- **DeepSeek V4.1 Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: deepseek-v4.1-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,06 / 0,12 USD por millón de tokens (entrada / salida). Es de la familia DeepSeek, que nombraste. En Ollama Cloud gratis da 402 (de pago). AA lo midió con esfuerzo Max.
- **GPT-6 Luna:** Para ti hoy: gratis solo dentro de la app Codex con tu ChatGPT Free; por API, de pago. Sin clave de API, así que el router no puede usarlo; según la doc está 'sujeto a despliegue' y no hay cifras de uso. Precio en OpenRouter: 0,1 / 0,5 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. No se sabe qué nivel de esfuerzo da Codex Free; con esfuerzo Low su índice de AA baja a 21,5. AA lo midió con esfuerzo Max.
- **Beam 1.0:** Para ti hoy: gratis con tus claves. Vías: Ollama Cloud beam. Se da por hecho que el 'beam' de Ollama Cloud es este Beam 1.0 (SUPUESTO: Ollama no publica la versión).
- **Inkling Small:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto.
- **Inkling:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto. AA lo midió con esfuerzo Xhigh.
- **Nemotron 3.5 Super VL:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3.5-super-vl:free. Ve imágenes. En OpenRouter gratis admite 1.000.000 tokens de contexto.
- **Nemotron 3 Ultra 550B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3-ultra-550b-a55b:free · Ollama Cloud nemotron-3-ultra. También gratis dentro de opencode (nemotron-3-ultra-free). En OpenRouter gratis admite hasta 1.000.000 tokens de contexto.

## Fuente

- Prueba: Humanity's Last Exam (HLE), % de aciertos, medido por Artificial Analysis (mejor nivel de esfuerzo de cada modelo)
- Enlace: https://artificialanalysis.ai/leaderboards/models
- Fecha del dato: 2026-10-18
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
