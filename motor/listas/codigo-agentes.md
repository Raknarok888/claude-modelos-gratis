# Programar como agente: arreglar código real, usar la terminal y las herramientas

**Para qué sirve:** Para elegir modelo cuando el trabajo es de agente: que abra archivos, ejecute comandos en la terminal y termine la tarea solo, como hace Claude Code.

Datos del 18-10-2026 · Anthropic como referencia: Claude Opus 5.5 (Max): 59,6 %. El mejor de toda la tabla es Claude Sonnet 5.5 (Max): 63,6 %.

| Puesto | Modelo | Nota | Dónde es gratis hoy |
|---|---|---|---|
| 1 | GPT-6 Astra (OpenAI) | 59,6 % | De pago (OpenRouter) |
| 2 | Gemini 4 Argon (Google) | 57,1 % | De pago (OpenRouter) |
| 3 | Muse Wonder Full (Meta) | 57,1 % | Sin vía conocida |
| 4 | GLM-5.3 (Z.ai) | 41,9 % | De pago (OpenRouter) |
| 5 | Qwen3.8 Max (Alibaba) | 38,9 % | De pago (OpenRouter) |
| 6 | GLM-5.3-Flash (Z.ai) | 32,8 % | Solo dentro de opencode (`glm-5.3-flash-free`) |
| 7 | DeepSeek V4.1 Flash (DeepSeek) | 26,8 % | Solo dentro de opencode (`deepseek-v4.1-flash-free`) |
| 8 | Kimi K3 (Moonshot AI) | 12,6 % | De pago (OpenRouter) |
| 9 | GPT-6 Luna (OpenAI) | 12,6 % | Solo en la app Codex (tu ChatGPT Free) |
| 10 | Beam 1.0 (Reflection AI) | 3,0 % | Ollama Cloud (`beam`) |
| 11 | Inkling (Thinking Machines) | 1,0 % | No por el router: OpenRouter solo desde apps de su lista |
| 12 | Nemotron 3 Ultra 550B (NVIDIA) | 0,5 % | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) · Ollama Cloud (`nemotron-3-ultra`) |

## Cómo leerla

- Es la prueba más dura de todas: el mejor que no es de Anthropic resuelve el 59,6 % de las tareas, igual que Opus 5.5.
- Los gratis que puedes usar con tus claves (Beam, Nemotron 3 Ultra) resuelven entre 0 y 3 de cada 100: sirven para preguntas y código suelto, no para dejarlos solos con la terminal.
- Lo mejor gratis para esto es GLM-5.3-Flash y DeepSeek V4.1 Flash, pero solo dentro de la app opencode.

## Qué se dejó fuera y por qué

Lista recortada (la tabla tiene más de 100 modelos): arriba los mejores como referencia, luego los de las familias que nombraste, los gratis dentro de opencode o Codex y los gratis que puedes usar con tus claves. Fuera de la lista: GPT-6.1 Sol 56,1 %, Muse Wonder 52,0 %, GPT-5.6 Terra 35,4 %, MiMo-V2.6-Pro 34,8 %, Step 5 Preview, Muse Spark 1.3 y Ling 3.1 Flash 33,3 %, Mistral Large 4 Preview 26,8 %, Grok 4.7 25,8 % (todos de pago); Inkling Small 1,0 %; Gemma 4 31B, gpt-oss 120B y Nemotron 3.5 Super VL 0,0 %. Se eligió esta prueba y no SWE-bench Verified ni Aider porque esas dejaron de actualizarse en 2026-02 y 2025-10.

## Notas por modelo

- **GPT-6 Astra:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 10 / 50 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. La vía gratis de Codex que se encontró es para GPT-6 Luna, no para este. AA lo midió con esfuerzo Xhigh.
- **Gemini 4 Argon:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 2 / 10 USD por millón de tokens (entrada / salida). Es de la familia Gemini, que nombraste. La cuota gratis de Antigravity CLI no está verificada y no tienes clave de Google. AA lo midió con esfuerzo High.
- **Muse Wonder Full:** Para ti hoy: no lo puedes usar (no está en OpenRouter y no se encontró otra vía). En OpenRouter solo está 'Muse Wonder' (sin Full), de pago. AA lo midió con esfuerzo Max.
- **GLM-5.3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,079 / 1,4 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402. Su hermano GLM-5.3-Flash es gratis dentro de opencode. AA lo midió con esfuerzo Max.
- **Qwen3.8 Max:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 2 / 6 USD por millón de tokens (entrada / salida). Es de la familia Qwen, que nombraste.
- **GLM-5.3-Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: glm-5.3-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,048 / 0,2 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402 (de pago).
- **DeepSeek V4.1 Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: deepseek-v4.1-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,06 / 0,12 USD por millón de tokens (entrada / salida). Es de la familia DeepSeek, que nombraste. En Ollama Cloud gratis da 402 (de pago). AA lo midió con esfuerzo Max.
- **Kimi K3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,249 / 11,936 USD por millón de tokens (entrada / salida). Es de la familia Kimi, que nombraste. En Ollama Cloud gratis da 402. Licencia propia con límites comerciales. AA lo midió con esfuerzo Max. Muy flojo en terminal para lo bueno que es en otras pruebas.
- **GPT-6 Luna:** Para ti hoy: gratis solo dentro de la app Codex con tu ChatGPT Free; por API, de pago. Sin clave de API, así que el router no puede usarlo; según la doc está 'sujeto a despliegue' y no hay cifras de uso. Precio en OpenRouter: 0,1 / 0,5 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. No se sabe qué nivel de esfuerzo da Codex Free; con esfuerzo Low su índice de AA baja a 21,5. AA lo midió con esfuerzo Max.
- **Beam 1.0:** Para ti hoy: gratis con tus claves. Vías: Ollama Cloud beam. Se da por hecho que el 'beam' de Ollama Cloud es este Beam 1.0 (SUPUESTO: Ollama no publica la versión).
- **Inkling:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto. AA lo midió con esfuerzo Xhigh.
- **Nemotron 3 Ultra 550B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3-ultra-550b-a55b:free · Ollama Cloud nemotron-3-ultra. También gratis dentro de opencode (nemotron-3-ultra-free). En OpenRouter gratis admite hasta 1.000.000 tokens de contexto.

## Fuente

- Prueba: Terminal-Bench 4.0 medido por Artificial Analysis (66 tareas de terminal con el mismo arnés para todos; % de intentos resueltos; mejor nivel de esfuerzo de cada modelo)
- Enlace: https://artificialanalysis.ai/leaderboards/models
- Fecha del dato: 2026-10-18
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
