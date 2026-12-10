# Entender imágenes

**Para qué sirve:** Para elegir el modelo que mejor entiende fotos, capturas de pantalla, gráficos y documentos escaneados, según votos de personas a ciegas.

| Puesto | Modelo | Puntuación | ¿Gratis hoy para ti? |
|---|---|---|---|
| 1 | Gemini 3.7 Flash (High) (Google) | 1316,0 puntos Elo | No (de pago) |
| 2 | Gemini 3.8 Flash (High) (Google) | 1314,1 puntos Elo | Con clave de Google AI Studio (no la tienes) |
| 3 | Qwen3.8 Max (Alibaba) | 1313,6 puntos Elo | No (de pago) |
| 4 | Muse Spark 1.3 (Max) (Meta) | 1309,3 puntos Elo | No (de pago) |
| 5 | GPT-5.4 (High) (OpenAI) | 1303,2 puntos Elo | No (de pago) |
| 6 | GLM-5.3 Flash (Z.ai) | 1296,0 puntos Elo | Solo dentro de la app opencode |
| 7 | Grok 4.5 (xAI) | 1288,2 puntos Elo | No (de pago) |
| 8 | Kimi K2.6 (Moonshot) | 1282,8 puntos Elo | No (de pago) |
| 9 | Gemma 4 31B (Google) | 1276,8 puntos Elo | Sí: OpenRouter (`google/gemma-4-31b-it:free`) y Ollama Cloud (`gemma4:31b`) |
| 10 | DeepSeek V4.1 Flash (Max) (DeepSeek) | 1276,6 puntos Elo | Solo dentro de la app opencode |
| 11 | Gemma 4 26B (A4B) (Google) | 1259,7 puntos Elo | Sí: OpenRouter (`google/gemma-4-26b-a4b-it:free`) |
| 12 | Inkling Small (Thinking Machines) | 1235,3 puntos Elo | No por el router: OpenRouter solo desde apps de su lista |

**Aviso:** Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Referencia Anthropic (no entra en la lista):** Claude Fable 5 (High) 1324,0 es el 1.º de toda la tabla; Claude Opus 5.5 (High) 1320,5 es el 2.º.

## Cómo leerla

Más puntos = la gente prefirió cómo describe o explica una imagen. Los datos son del 9 de octubre. Para pasar capturas o fotos con lo que ya tienes gratis, usa Gemma 4 31B (puesto 9): es el que más votos tiene y el mejor de los gratis.

## Notas por modelo

- **1. Gemini 3.7 Flash (High):** Familia Gemini. De pago (0,75 / 3,75 USD por millón en OpenRouter). Puesto real 6.
- **2. Gemini 3.8 Flash (High):** Familia Gemini. Gratis en Google AI Studio con una clave de Google que no tienes; si no, de pago. Puesto real 8.
- **3. Qwen3.8 Max:** Familia Qwen. Cerrado y de pago. Puesto real 9.
- **4. Muse Spark 1.3 (Max):** De Meta, la empresa de Llama, pero no es Llama. De pago. Puesto real 13.
- **5. GPT-5.4 (High):** Familia GPT (la de ChatGPT). De pago por API. Puesto real 18.
- **6. GLM-5.3 Flash:** Familia GLM. El mejor de pesos abiertos en imágenes. Gratis solo dentro de opencode (glm-5.3-flash-free); por API muy barato. Puesto real 23.
- **7. Grok 4.5:** Familia Grok. De pago. Puesto real 31. Cifra leída del archivo oficial el 18-10.
- **8. Kimi K2.6:** Familia Kimi (licencia Modified MIT). De pago: en Ollama Cloud kimi-k2.6 da 402 con tu plan gratis. Puesto real 33.
- **9. Gemma 4 31B:** Familia Gemma (la abierta de Google, no es Gemini). El mejor en imágenes de lo que ya puedes usar gratis, y con 39.669 votos: cifra sólida. Puesto real 38.
- **10. DeepSeek V4.1 Flash (Max):** Familia DeepSeek. Gratis solo dentro de opencode; por API de pago y barato. Puesto real 39.
- **11. Gemma 4 26B (A4B):** Familia Gemma. Gratis en OpenRouter. Puesto real 55. Cifra leída del archivo oficial el 18-10.
- **12. Inkling Small:** En OpenRouter solo desde apps de su lista, no por el router; acepta imagen y audio. Puesto real 75. Cifra leída del archivo oficial el 18-10.

## Más detalles

Selección, no la tabla entera; cada fila dice su puesto real contando a Anthropic. Las cifras de Grok 4.5, Gemma 4 26B e Inkling Small se leyeron el 18-10 del mismo archivo oficial (no venían en el informe L11). Nemotron 3.5 Super VL (gratis en OpenRouter y hecho para imagen) no tiene puntuación en esta arena, por eso no entra. La categoría «captioning» del informe (K5) es dato viejo con pocos votos: no se usa. Otras familias: Mistral Medium 3.5 1223,1 (puesto 82) y Llama 4 Maverick 1141,6 (puesto 120), ambos lejos. Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Fuente:** [https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/tree/main/vision](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/tree/main/vision) · **Fecha del dato:** 2026-10-09 · **Qué se mide:** LMArena Vision, categoría «overall»: puntuación Elo (Bradley-Terry), archivo oficial vision/latest con datos del 2026-10-09 · **Independiente del fabricante:** sí
