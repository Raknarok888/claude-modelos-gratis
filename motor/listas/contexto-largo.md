# Contexto largo: no perder el hilo con documentos enormes

**Para qué sirve:** Para cuando le pasas al modelo muchos archivos o documentos largos y necesitas que encuentre y junte datos repartidos por todo el texto.

Datos del 18-10-2026 · Anthropic como referencia: Claude Fable 5.1 (Max): 85,3 %; Claude Opus 5.5 (Max): 84,7 %.

| Puesto | Modelo | Nota | Dónde es gratis hoy |
|---|---|---|---|
| 1 | Kimi K3 (Moonshot AI) | 88,7 % | De pago (OpenRouter) |
| 2 | Step 5 Preview (StepFun) | 88,3 % | De pago (OpenRouter) |
| 3 | MiMo-V2.6-Pro (Xiaomi) | 86,3 % | De pago (OpenRouter) |
| 4 | Gemini 3.8 Flash (Google) | 84,0 % | Con clave de Google que no tienes |
| 5 | DeepSeek V4.1 Flash (DeepSeek) | 84,0 % | Solo dentro de opencode (`deepseek-v4.1-flash-free`) |
| 6 | GPT-6 Luna (OpenAI) | 83,3 % | Solo en la app Codex (tu ChatGPT Free) |
| 7 | GLM-5.3-Flash (Z.ai) | 80,0 % | Solo dentro de opencode (`glm-5.3-flash-free`) |
| 8 | Nemotron 3 Ultra 550B (NVIDIA) | 79,3 % | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) · Ollama Cloud (`nemotron-3-ultra`) |
| 9 | Beam 1.0 (Reflection AI) | 78,0 % | Ollama Cloud (`beam`) |
| 10 | Inkling (Thinking Machines) | 77,3 % | No por el router: OpenRouter solo desde apps de su lista |
| 11 | Inkling Small (Thinking Machines) | 75,7 % | No por el router: OpenRouter solo desde apps de su lista |
| 12 | Gemma 4 31B (Google) | 69,7 % | OpenRouter (`google/gemma-4-31b-it:free`) · Ollama Cloud (`gemma4:31b`) |

## Cómo leerla

- Kimi K3, Step 5 y MiMo-V2.6-Pro superan aquí incluso a Anthropic, pero por 1-4 puntos en una prueba de pocas preguntas: tómalo como empate.
- Entre los gratis con tus claves, Nemotron 3 Ultra y Beam aguantan bien documentos largos; Nemotron 3 Ultra admite hasta un millón de tokens en OpenRouter.
- Que un modelo admita mucho texto no quiere decir que lo entienda: por eso esta lista usa aciertos, no tamaño de ventana.

## Qué se dejó fuera y por qué

Lista recortada: los tres mejores, los de las familias que nombraste, los gratis dentro de opencode o Codex y los gratis con tus claves. No se usa el tamaño de ventana declarado porque no mide calidad (Llama 4 Scout declara 10 millones de tokens y saca 27,7 % aquí). Fuera de la lista: GPT-6.1 Sol 84,0 % (de pago); gratis: Nemotron 3.5 Super VL 69,0 %, Nemotron 3.5 Lightning 60,3 %, gpt-oss 120B 52,0 %.

## Notas por modelo

- **Kimi K3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,249 / 11,936 USD por millón de tokens (entrada / salida). Es de la familia Kimi, que nombraste. En Ollama Cloud gratis da 402. Licencia propia con límites comerciales. AA lo midió con esfuerzo Max.
- **Step 5 Preview:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 1 / 2,7 USD por millón de tokens (entrada / salida).
- **MiMo-V2.6-Pro:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,435 / 0,87 USD por millón de tokens (entrada / salida). Pesos abiertos; licencia no confirmada.
- **Gemini 3.8 Flash:** Para ti hoy: gratis solo con una clave de Google AI Studio, que no tienes; si no, de pago. Límite gratis reportado por un usuario: 20 peticiones/día; Google usa lo que envías para mejorar sus productos. Precio en OpenRouter: 0,825 / 4,125 USD por millón de tokens (entrada / salida). Es de la familia Gemini, que nombraste. AA lo midió con esfuerzo Medium.
- **DeepSeek V4.1 Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: deepseek-v4.1-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,06 / 0,12 USD por millón de tokens (entrada / salida). Es de la familia DeepSeek, que nombraste. En Ollama Cloud gratis da 402 (de pago). AA lo midió con esfuerzo Max.
- **GPT-6 Luna:** Para ti hoy: gratis solo dentro de la app Codex con tu ChatGPT Free; por API, de pago. Sin clave de API, así que el router no puede usarlo; según la doc está 'sujeto a despliegue' y no hay cifras de uso. Precio en OpenRouter: 0,1 / 0,5 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste. No se sabe qué nivel de esfuerzo da Codex Free; con esfuerzo Low su índice de AA baja a 21,5. AA lo midió con esfuerzo Max.
- **GLM-5.3-Flash:** Para ti hoy: gratis solo dentro de la app opencode, que ya tienes; por API, de pago. Id en opencode: glm-5.3-flash-free (el router no puede usarlo). Precio en OpenRouter: 0,048 / 0,2 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402 (de pago).
- **Nemotron 3 Ultra 550B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter nvidia/nemotron-3-ultra-550b-a55b:free · Ollama Cloud nemotron-3-ultra. También gratis dentro de opencode (nemotron-3-ultra-free). En OpenRouter gratis admite hasta 1.000.000 tokens de contexto.
- **Beam 1.0:** Para ti hoy: gratis con tus claves. Vías: Ollama Cloud beam. Se da por hecho que el 'beam' de Ollama Cloud es este Beam 1.0 (SUPUESTO: Ollama no publica la versión).
- **Inkling:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto. AA lo midió con esfuerzo Xhigh.
- **Inkling Small:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto.
- **Gemma 4 31B:** Para ti hoy: gratis con tus claves. Vías: OpenRouter google/gemma-4-31b-it:free · Ollama Cloud gemma4:31b. Es de Google pero no es Gemini: es su modelo abierto pequeño.

## Fuente

- Prueba: AA-LCR (Long Context Reasoning) de Artificial Analysis, % de aciertos en preguntas que obligan a cruzar datos de varios documentos largos (mejor nivel de esfuerzo de cada modelo)
- Enlace: https://artificialanalysis.ai/leaderboards/models
- Fecha del dato: 2026-10-18
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
