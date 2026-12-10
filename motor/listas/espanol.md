# Español y otros idiomas

**Para qué sirve:** Para elegir qué modelo escribe y entiende mejor el español, según los votos de personas que comparan dos respuestas sin saber de quién son.

| Puesto | Modelo | Puntuación | ¿Gratis hoy para ti? |
|---|---|---|---|
| 1 | Gemini 4 Argon (High) (Google) | 1504,4 puntos Elo | No (de pago) |
| 2 | Muse Spark 1.3 (Max) (Meta) | 1495,5 puntos Elo | No (de pago) |
| 3 | Qwen3.8 Max (Alibaba) | 1491,7 puntos Elo | No (de pago) |
| 4 | GLM-5.2 Max (Z.ai) | 1477,7 puntos Elo | No (de pago) |
| 5 | GLM-5.3 Flash (Z.ai) | 1476,3 puntos Elo | Solo dentro de la app opencode |
| 6 | Kimi K3 (Max) (Moonshot) | 1470,8 puntos Elo | No (de pago) |
| 7 | DeepSeek V4.1 Flash (Max) (DeepSeek) | 1458,6 puntos Elo | Solo dentro de la app opencode |
| 8 | Nemotron 3 Ultra (NVIDIA) | 1454,1 puntos Elo | Sí: OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) y Ollama Cloud (`nemotron-3-ultra`) |
| 9 | Inkling (Thinking Machines) | 1447,0 puntos Elo | No por el router: OpenRouter solo desde apps de su lista |
| 10 | Gemma 4 31B (Google) | 1443,4 puntos Elo | Sí: OpenRouter (`google/gemma-4-31b-it:free`) y Ollama Cloud (`gemma4:31b`) |
| 11 | Inkling Small (Thinking Machines) | 1421,5 puntos Elo | No por el router: OpenRouter solo desde apps de su lista; dio 403 en una prueba del 18-10 |
| 12 | Gemma 4 26B (A4B) (Google) | 1417,1 puntos Elo | Sí: OpenRouter (`google/gemma-4-26b-a4b-it:free`) |
| 13 | Nemotron 3 Super (NVIDIA) | 1416,7 puntos Elo | Sí: OpenRouter (`nvidia/nemotron-3-super-120b-a12b:free`) y Ollama Cloud (`nemotron-3-super`) |
| 14 | gpt-oss-120b (OpenAI) | 1388,7 puntos Elo | Sí: Ollama Cloud (`gpt-oss:120b`) |

**Aviso:** Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Referencia Anthropic (no entra en la lista):** Claude Fable 5.1 (Max) 1520,5 es el 1.º de toda la tabla; Claude Opus 5.5 (High) 1519,0 es el 3.º.

## Cómo leerla

Más puntos = la gente prefirió más sus respuestas en español. Diferencias de menos de unos 20 puntos no son seguras, sobre todo con pocos votos. Arriba están los de pago; los gratis que ya puedes usar empiezan en el puesto 8 (Nemotron 3 Ultra). Para hablar o escribir en español te sirven; para tareas difíciles, no esperes lo mismo que de los primeros.

## Notas por modelo

- **1. Gemini 4 Argon (High):** Familia Gemini. Solo de pago por API: no hay vía gratis en tu mapa. Puesto real 6. Ojo: solo 225 votos (margen 1466-1543), su puesto es poco seguro.
- **2. Muse Spark 1.3 (Max):** De Meta, la empresa de Llama, pero no es Llama. De pago. Puesto real 9; 554 votos.
- **3. Qwen3.8 Max:** Familia Qwen. Cerrado y de pago. Puesto real 11. Los Qwen gratis que existen (Qwen 3.8 27B en Groq o Cerebras, Qwen 3.8 Flash en Alibaba) piden claves que no tienes.
- **4. GLM-5.2 Max:** Familia GLM, pesos abiertos (MIT). De pago: en Ollama Cloud glm-5.2 da 402 con tu plan gratis. Puesto real 17. Con control de estilo sube a 1478,4.
- **5. GLM-5.3 Flash:** Familia GLM, abierto (MIT). Gratis solo dentro de la app opencode (glm-5.3-flash-free), el enrutador no puede usarlo; por API es muy barato (0,048 / 0,20 USD por millón en OpenRouter). Puesto real 18.
- **6. Kimi K3 (Max):** Familia Kimi. Pesos publicados con licencia propia (Kimi K3 license, con límites comerciales). Solo de pago: en Ollama Cloud kimi-k3 da 402 con tu plan gratis y en OpenRouter cuesta 0,249 / 11,94 USD por millón. Puesto real 25. Con control de estilo empata 1.º entre los abiertos (1478,4).
- **7. DeepSeek V4.1 Flash (Max):** Familia DeepSeek, abierto (MIT). Gratis solo dentro de opencode (deepseek-v4.1-flash-free); por API de pago y barato; en Ollama Cloud da 402 con tu plan gratis. Puesto real 40; 435 votos.
- **8. Nemotron 3 Ultra:** El mejor en español de lo que ya puedes usar gratis. Medido como nvidia-nemotron-3-ultra-550b-a55b-nvfp4 (versión comprimida NVFP4). Puesto real 50; 453 votos. Cifra leída del archivo oficial el 18-10 (no venía en el informe).
- **9. Inkling:** En OpenRouter solo desde apps de su lista, no por el router. No deja obligarle a usar una herramienta: para agentes, mejor otro. Puesto real 65. Cifra leída del archivo oficial el 18-10.
- **10. Gemma 4 31B:** Familia Gemma, la abierta de Google (hermana de Gemini, no es Gemini). Gratis. En la prueba del 18-10 OpenRouter dio 429 (límite pasajero). Puesto real 75; solo 253 votos. Cifra leída del archivo oficial el 18-10.
- **11. Inkling Small:** En OpenRouter solo desde apps de su lista, no por el router. Puesto real 109; 966 votos. Cifra leída del archivo oficial text/latest el 18-10 (auditoría). Faltaba: tiene más nota que Nemotron 3 Super. El 18-10 a las 19:38 dio 403 por OpenRouter en una prueba del router.
- **12. Gemma 4 26B (A4B):** Familia Gemma. Gratis en OpenRouter. Puesto real 120; solo 203 votos. Cifra leída del archivo oficial text/latest el 18-10 (auditoría). Faltaba: tiene más nota que Nemotron 3 Super.
- **13. Nemotron 3 Super:** Gratis; el 18-10 hizo bien una llamada a herramienta con tu clave por OpenRouter y por Ollama Cloud. Puesto real 121. Cifra leída del archivo oficial el 18-10.
- **14. gpt-oss-120b:** Familia GPT de OpenAI (la de ChatGPT), versión de pesos abiertos. Gratis en Ollama Cloud. Puesto real 157. Cifra leída del archivo oficial el 18-10.

## Más detalles

Selección, no la tabla entera: los 3 mejores que no son de Anthropic, los mejores de pesos abiertos de las familias que pediste y los mejores gratis que ya puedes usar. Entre una fila y otra puede haber modelos que no salen aquí; cada fila dice su puesto real en la tabla completa (contando a Anthropic). Las cifras de Nemotron 3 Ultra, Inkling, Gemma 4 31B, Inkling Small, Gemma 4 26B, Nemotron 3 Super y gpt-oss-120b se leyeron el 18-10 del mismo archivo oficial (no venían en el informe L11). Con control de estilo (la vista por defecto de la web) el orden cambia algo: GLM-5.2 Max y Kimi K3 empatan a 1478,4. Otras familias que nombraste, ninguna gratis para ti hoy: GPT-5.6 Terra xhigh 1449,9 (puesto 60) y GPT-6 Astra max 1422,6 (puesto 108); Grok 4.5 1451,3 (puesto 57); Mistral Large 4 1443,1 (puesto 76); Llama 4 Maverick 1293,1 (puesto 217). Gemini 3.8 Flash (1485,7, puesto 14) es gratis en Google AI Studio si sacas una clave de Google. Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Fuente:** [https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/tree/main/text](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/tree/main/text) · **Fecha del dato:** 2026-10-15 · **Qué se mide:** LMArena (texto), categoría «spanish»: puntuación Elo (Bradley-Terry) sin control de estilo, archivo oficial text/latest publicado el 2026-10-15 · **Independiente del fabricante:** sí
