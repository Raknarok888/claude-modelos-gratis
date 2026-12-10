# Más barato por calidad

**Para qué sirve:** Para gastar lo menos posible: primero lo gratis que ya puedes usar y después los de pago más baratos que todavía son listos.

| Puesto | Modelo | Puntuación | ¿Gratis hoy para ti? |
|---|---|---|---|
| 1 | Beam 1.0 (Reflection) | 0 USD/M · índice 30,3 | Sí: Ollama Cloud (`beam`) |
| 2 | Nemotron 3.5 Super VL (NVIDIA) | 0 USD/M · índice 26,5 | Sí: OpenRouter (`nvidia/nemotron-3.5-super-vl:free`) |
| 3 | Inkling Small (Thinking Machines) | 0 USD/M · índice 25,7 | No por el router: OpenRouter solo desde apps de su lista |
| 4 | Inkling (Thinking Machines) | 0 USD/M · índice 25,0 | No por el router: OpenRouter solo desde apps de su lista |
| 5 | Nemotron 3 Ultra (NVIDIA) | 0 USD/M · índice 22,9 | Sí: OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) y Ollama Cloud (`nemotron-3-ultra`) |
| 6 | GLM-5.3 Flash (Z.ai) | 0,086 USD/M · índice 41,8 | Solo dentro de la app opencode |
| 7 | Ling 3.1 Flash (InclusionAI) | 0,112 USD/M · índice 41,1 | No (de pago) |
| 8 | MiMo-V2.6-Flash (Xiaomi) | 0,175 USD/M · índice 37,9 | Solo dentro de la app opencode |
| 9 | GPT-6 Luna (OpenAI) | 0,200 USD/M · índice 38,1 | Solo dentro de Codex con tu ChatGPT Free (sin API) |
| 10 | DeepSeek V4.1 Flash (1017) (DeepSeek) | 0,262 USD/M · índice 39,5 | Solo dentro de la app opencode |
| 11 | GLM-5.3 (Z.ai) | 0,409 USD/M · índice 44,8 | No (de pago) |
| 12 | MiMo-V2.6-Pro (Xiaomi) | 0,544 USD/M · índice 46,3 | No (de pago) |

**Aviso:** Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Referencia Anthropic (no entra en la lista):** Claude Opus 5.5: 4 USD entrada y 20 USD salida por millón en OpenRouter (unos 8 USD/M en la misma mezcla 3:1, cuenta nuestra); índice 57,6.

## Cómo leerla

Arriba lo que te sale gratis hoy, ordenado por lo listo que es (índice de 0 a 100); debajo, lo de pago más barato que aún es listo. El índice de los gratis (22-30) está muy por debajo del de Opus 5.5 (57,6): sirven para tareas fáciles. Si un día pagas, GLM-5.3 Flash da índice 41,8 por menos de 0,09 USD por millón de tokens.

## Notas por modelo

- **1. Beam 1.0:** Gratis para ti en Ollama Cloud (probado el 18-10); en OpenRouter es de pago. OpenRouter no publica su índice: el 30,3 sale de la tabla de Artificial Analysis del 18-10. Según https://ollama.com/api/show, en Ollama Cloud admite herramientas y 1.048.576 tokens de contexto.
- **2. Nemotron 3.5 Super VL:** Gratis en OpenRouter; acepta imagen y vídeo; 1.000.000 de contexto. El más rápido de los gratis (409 tokens/s según AA).
- **3. Inkling Small:** En OpenRouter solo desde apps de su lista, no por el router. No deja obligarle a usar una herramienta.
- **4. Inkling:** En OpenRouter solo desde apps de su lista, no por el router. No deja obligarle a usar una herramienta.
- **5. Nemotron 3 Ultra:** Gratis en OpenRouter (1.000.000 de contexto) y en Ollama Cloud. El mejor gratis en español.
- **6. GLM-5.3 Flash:** Familia GLM. El de pago más barato que todavía es listo (entrada 0,048, salida 0,20). Gratis solo dentro de opencode (glm-5.3-flash-free). La tabla de AA lo pone más caro (0,15 / 0,50).
- **7. Ling 3.1 Flash:** Solo texto, 262.144 de contexto. Gratis en Requesty, donde no tienes clave.
- **8. MiMo-V2.6-Flash:** Gratis solo dentro de opencode (mimo-v2.6-flash-free). Lento según AA (49,4 tokens/s).
- **9. GPT-6 Luna:** Familia GPT (la de ChatGPT). Con tu ChatGPT Free solo se usa dentro de Codex, sin clave de API, así que el enrutador no puede usarlo; por API es de pago.
- **10. DeepSeek V4.1 Flash (1017):** Familia DeepSeek. Precio en horas valle (0,15 / 0,60); en horas punta el doble (0,30 / 1,20). Gratis solo dentro de opencode. Existe otra versión, deepseek-v4.1-flash, a 0,075 USD/M pero con índice 24,7.
- **11. GLM-5.3:** Familia GLM. Hoy en OpenRouter 0,079 / 1,40; en la API de Z.ai y en AA figura 1,40 / 4,40. En Ollama Cloud da 402 con tu plan gratis.
- **12. MiMo-V2.6-Pro:** El de pesos abiertos más listo según AA (46,3). De pago (0,435 / 0,87).

## Más detalles

Los gratis tienen índice 22,9-30,3 frente a 37,9-46,3 de los de pago baratos: gratis no es igual de listo. Límites de OpenRouter gratis: 20 peticiones por minuto y 50 al día si no has comprado créditos (1.000 al día si compras 10 o más); 50 al día no da para una sesión larga de Claude Code. Otros gratis con índice más bajo: Gemma 4 26B 16,7 (OpenRouter), Gemma 4 31B 14,7 (OpenRouter y Ollama Cloud), Nemotron 3.5 Lightning 12,9, Nemotron 3 Super 12,8 (OpenRouter y Ollama Cloud; hizo bien una llamada a herramienta el 18-10), gpt-oss-120b 11,6 (Ollama Cloud; índice de la API de OpenRouter), Nemotron 3 Nano Omni 10,3, North Mini Code 9,9, LFM 2.5 8,4. Laguna S/XS 2.1, Xing 4.0 y dots 3 Note no tienen índice. Kimi K3 (índice 43,6) no entra: barato de entrada (0,249) pero caro de salida (11,94). Los precios de OpenRouter cambian y a veces son más bajos que los oficiales. Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Fuente:** [https://openrouter.ai/api/v1/models](https://openrouter.ai/api/v1/models) · **Fecha del dato:** 2026-10-18 · **Qué se mide:** Precio en USD por millón de tokens, mezcla 3:1 (3 partes de entrada por 1 de salida), según la API pública de OpenRouter el 2026-10-18, junto al Artificial Analysis Intelligence Index (0-100) que publica la misma API. Manda el precio, de menor a mayor; lo gratis que el usuario ya puede usar vale 0 y, entre lo gratis, manda el índice. De pago solo entran los de índice 35 o más (lista K7 del informe L11). · **Independiente del fabricante:** sí
