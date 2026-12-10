# Los mejores modelos GRATIS que puedes usar HOY para trabajar como agente de código

**Para qué sirve:** Para saber qué modelo gratis poner cuando se te acaben los créditos de Claude: solo entran los que funcionan hoy con tus claves (OpenRouter u Ollama Cloud) y aceptan herramientas, como necesita Claude Code.

Datos del 18-10-2026 · Anthropic como referencia: Claude Opus 5.5 (Max): 59,6 % en la misma prueba. El mejor gratis de esta lista (Beam 1.0) saca 3,0 %.

## Conclusión

- El mejor gratis hoy para trabajar como agente es **Beam 1.0 por Ollama Cloud** (`beam`): 3,0 % de tareas de terminal resueltas e índice 30,3.
- Detrás van **Nemotron 3 Ultra** (por Ollama Cloud u OpenRouter) y los pequeños de NVIDIA. Inkling Small e Inkling saldrían segundos, pero OpenRouter solo los deja usar desde apps de su lista: con el router dan 403 (medido el 18-10).
- Todos están muy lejos de Opus 5.5 (59,6 %): úsalos para tareas cortas y guiadas, no para dejarlos solos con la terminal en algo largo.

| Puesto | Modelo | Nota | Dónde es gratis hoy | Alias en el catálogo |
|---|---|---|---|---|
| 1 | Beam 1.0 (Reflection AI) | 3,0 % | Ollama Cloud (`beam`) | `beam-ollama` |
| 2 | Nemotron 3 Ultra 550B (NVIDIA) | 0,5 % | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) · Ollama Cloud (`nemotron-3-ultra`) | `nemotron-ultra-ollama` |
| 3 | Nemotron 3.5 Lightning (NVIDIA) | 0,5 % | OpenRouter (`nvidia/nemotron-3.5-lightning:free`) | `nemotron-lightning` |
| 4 | North Mini Code (Cohere) | 0,5 % | OpenRouter (`cohere/north-mini-code:free`) | `north-mini-code` |
| 5 | Nemotron 3.5 Super VL (NVIDIA) | 0,0 % | OpenRouter (`nvidia/nemotron-3.5-super-vl:free`) | `nemotron-super-vl` |
| 6 | Gemma 4 31B (Google) | 0,0 % | OpenRouter (`google/gemma-4-31b-it:free`) · Ollama Cloud (`gemma4:31b`) | `gemma4-31b-ollama` |
| 7 | gpt-oss 120B (OpenAI) | 0,0 % | Ollama Cloud (`gpt-oss:120b`) | `gpt-oss-120b-ollama` |
| 8 | gpt-oss 20B (OpenAI) | 0,0 % | Ollama Cloud (`gpt-oss:20b`) | `gpt-oss-20b-ollama` |
| 9 | Nemotron 3 Nano 30B (NVIDIA) | 0,0 % | Ollama Cloud (`nemotron-3-nano:30b`) | `nemotron-nano-ollama` |

## Cómo leerla

- La nota es el % de intentos resueltos en Terminal-Bench 4.0 (tareas reales de terminal). Las cifras encajan con 198 intentos por modelo (66 tareas por 3 intentos, cuenta nuestra): 0,5 % es 1 intento resuelto, 1,0 % son 2 y 3,0 % son 6.
- Con diferencias tan pequeñas el orden es casi un empate; lo desempata el índice de inteligencia de Artificial Analysis (la métrica de la lista conocimiento-general).
- Si un modelo tiene dos vías (OpenRouter y Ollama Cloud), cuando una te limita puedes usar la otra.
- OpenRouter gratis: 20 peticiones por minuto y 50 al día (1.000 al día si compras 10 créditos o más). Con 50 al día una sesión de Claude Code se agota pronto. Ollama Cloud gratis: cupo mensual sin cifra publicada y 1 petición a la vez.

## Qué se dejó fuera y por qué

Entran solo modelos con una vía usable_ahora=true en mapa_gratis.json y con herramientas (OpenRouter: su lista pública de modelos; Ollama: https://ollama.com/api/tags, consultado el 18-10). Los 9 tienen cifra en Terminal-Bench 4.0, así que no hizo falta rellenar con otra métrica. Fuera por no tener cifra en esa prueba: Nemotron 3 Super (OpenRouter y Ollama; el 18-10 hizo bien una llamada a herramienta con tu clave), Gemma 4 26B, Nemotron 3 Nano Omni, Laguna S 2.1 y Laguna XS 2.1 (Poolside; el fabricante dice 70,2 % en Terminal-Bench 2.1 para Laguna S, cifra propia y de otra versión de la prueba), Xing 4.0, dots 3 Note y el router openrouter/free. Fuera por puerta de OpenRouter: Inkling Small e Inkling (403, solo desde apps de su lista). Fuera a propósito: Nemotron 3.5 Content Safety (no acepta herramientas) y LFM 2.5 de 2,6B (demasiado pequeño).

## Notas por modelo

- **Beam 1.0:** Unos 6 intentos resueltos de 198 (cuenta nuestra). Índice de inteligencia 30,3, el más alto de los gratis. Se da por hecho que el 'beam' de Ollama Cloud es Beam 1.0 (SUPUESTO: Ollama no publica la versión; lo apoya que declare el mismo contexto, 1.048.576 tokens).
- **Nemotron 3 Ultra 550B:** 1 intento de 198. Índice 22,9. Tiene dos vías: si OpenRouter te limita, Ollama Cloud sirve el mismo modelo. En MCP-Atlas (herramientas) saca 63,1 % (Scale, alta del 17-09-2026).
- **Nemotron 3.5 Lightning:** 1 intento de 198. Índice 12,9. Pequeño (30B en total, 3B activos según OpenRouter) y rápido: 298,9 tokens/s en Artificial Analysis. Para tareas cortas.
- **North Mini Code:** 1 intento de 198. Índice 9,9. Está hecho para programar (30B en total, 3B activos según OpenRouter), pero en esta prueba no destaca.
- **Nemotron 3.5 Super VL:** No resolvió ninguna tarea de terminal, pero tiene índice 26,5 (2.º de los gratis) y es el gratis más rápido medido: 409,4 tokens/s (lista velocidad, puesto 3). Entiende imágenes.
- **Gemma 4 31B:** Índice 14,7. Por OpenRouter dio 429 el 18-10; por Ollama Cloud respondió. Entiende imágenes.
- **gpt-oss 120B:** Índice 11,6. Rápido: 228,6 tokens/s en Artificial Analysis.
- **gpt-oss 20B:** Índice 9,0. Pequeño y rápido (224,5 tokens/s), pero en el sondeo del 18-10 no usó la herramienta: no lo dejes solo como agente.
- **Nemotron 3 Nano 30B:** Índice 8,9 (versión con razonamiento). Pequeño y rápido: 251,6 tokens/s en Artificial Analysis. Se da por hecho que el nemotron-3-nano:30b de Ollama es este modelo (SUPUESTO por el nombre).

## Fuente

- Prueba: Terminal-Bench 4.0 medido por Artificial Analysis (la misma prueba que la lista codigo-agentes: 66 tareas de terminal, % de intentos resueltos, mejor nivel de esfuerzo de cada modelo). En empate decide el Artificial Analysis Intelligence Index (la métrica de conocimiento-general).
- Enlace: https://artificialanalysis.ai/leaderboards/models
- Fecha del dato: 2026-10-18
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- Qué modelos funcionan hoy: mapa_gratis.json y pruebas con tus claves del 18-10 (OpenRouter: Nemotron 3 Super respondió con herramienta, Gemma 4 31B dio 429; en el sondeo del router de las 19:41 también llamaron bien a la herramienta Nemotron 3 Ultra, 3.5 Super VL, 3 Nano Omni y North Mini Code; Inkling Small dio 403 a las 19:38; Inkling y Nemotron 3.5 Lightning no constan probados; Ollama Cloud: responden los 7 de esta lista y el sondeo del router comprobó la llamada a herramienta).
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
