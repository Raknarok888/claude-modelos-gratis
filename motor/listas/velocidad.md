# Rapidez al contestar

**Para qué sirve:** Para elegir un modelo que escriba la respuesta rápido: tareas sencillas, mucho volumen o agentes que dan muchas vueltas.

| Puesto | Modelo | Puntuación | ¿Gratis hoy para ti? |
|---|---|---|---|
| 1 | K2 Horizon 375B A23B (Institute of Foundation Models) | 1009,4 tokens/s | No (sin vía para ti) |
| 2 | Gemini 3.5 Flash-Lite (Google) | 437,0 tokens/s | Con clave de Google AI Studio (no la tienes) |
| 3 | Nemotron 3.5 Super VL (NVIDIA) | 409,4 tokens/s | Sí: OpenRouter (`nvidia/nemotron-3.5-super-vl:free`) |
| 4 | DeepSeek V4.1 Flash (sin razonar) (DeepSeek) | 365,6 tokens/s | Solo dentro de la app opencode |
| 5 | Ling-3.0-flash-Fin (InclusionAI) | 305,9 tokens/s | No (de pago) |
| 6 | Beam 1.0 (Reflection) | 302,6 tokens/s | Sí: Ollama Cloud (`beam`) |
| 7 | Muse Spark 1.3 (Xhigh) (Meta) | 287,9 tokens/s | No (de pago) |
| 8 | DeepSeek V4.1 Flash (Max) (DeepSeek) | 226,7 tokens/s | Solo dentro de la app opencode |
| 9 | Ling 3.1 Flash (InclusionAI) | 209,6 tokens/s | No (de pago) |
| 10 | Inkling (Xhigh) (Thinking Machines) | 205,9 tokens/s | No por el router: OpenRouter solo desde apps de su lista |
| 11 | Inkling Small (Thinking Machines) | 199,4 tokens/s | No por el router: OpenRouter solo desde apps de su lista |
| 12 | DeepSeek V4 Flash Vision (Max) (DeepSeek) | 188,7 tokens/s | No (de pago) |

**Aviso:** Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Referencia Anthropic (no entra en la lista):** Claude Haiku 5.5 (Max) 234,9 tokens/s, pero tarda 313,6 s en dar el primer token; Claude Opus 5.5 (Max) 97,3 tokens/s.

## Cómo leerla

Más tokens por segundo = escribe la respuesta más deprisa. Mira también el «primer token»: un modelo que tarda 20 s en empezar se siente lento aunque luego vuele. Estas medidas son en las API de pago; en las rutas gratis puede ir más lento. Los gratis más rápidos para ti: Nemotron 3.5 Super VL (OpenRouter) y Beam 1.0 (Ollama Cloud).

## Notas por modelo

- **1. K2 Horizon 375B A23B:** Índice 30,5; primer token en 2,3 s. AA le pone precio 0, pero no tienes ninguna vía para usarlo (no está en OpenRouter ni en tu mapa de vías gratis). Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **2. Gemini 3.5 Flash-Lite:** Familia Gemini. Índice 22,2; primer token 7,4 s. Gratis en Google AI Studio con una clave de Google que no tienes (unas 500 peticiones al día según un usuario, sin confirmar); si no, de pago. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **3. Nemotron 3.5 Super VL:** El más rápido de lo que ya puedes usar gratis. Índice 26,5; primer token 0,7 s. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **4. DeepSeek V4.1 Flash (sin razonar):** Familia DeepSeek. Índice 24,7; primer token 0,9 s. Gratis solo dentro de opencode (deepseek-v4.1-flash-free); por API de pago y barato. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **5. Ling-3.0-flash-Fin:** Índice 22,6; primer token 1,8 s. De pago; no tienes vía gratis. Cifra leída de AA el 18-10 (no venía en el informe). Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **6. Beam 1.0:** Índice 30,3; primer token 0,9 s. Gratis en Ollama Cloud (probado el 18-10). Cifra leída de AA el 18-10 (no venía en el informe). Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **7. Muse Spark 1.3 (Xhigh):** De Meta (no es Llama). Índice 45,1, pero tarda 22,9 s en dar el primer token: malo para agentes que hablan mucho. De pago. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **8. DeepSeek V4.1 Flash (Max):** Familia DeepSeek, modo con razonamiento. Índice 39,5; primer token 0,9 s. Gratis solo dentro de opencode; por API de pago. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **9. Ling 3.1 Flash:** Índice 41,1; primer token 1,8 s. De pago (0,075 / 0,225 USD por millón en OpenRouter); gratis en Requesty, donde no tienes clave. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **10. Inkling (Xhigh):** Índice 25,0; primer token 1,8 s. En OpenRouter solo desde apps de su lista, no por el router; no deja obligarle a usar una herramienta. Cifra leída de AA el 18-10 (no venía en el informe). Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **11. Inkling Small:** Índice 25,7; primer token 1,8 s. En OpenRouter solo desde apps de su lista, no por el router; no deja obligarle a usar una herramienta. Cifra leída de AA el 18-10 (no venía en el informe). Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.
- **12. DeepSeek V4 Flash Vision (Max):** Familia DeepSeek, variante con visión (AA no la marca de pesos abiertos). Índice 34,8; primer token 1,6 s. De pago. Proveedor de la medida: AA no lo dice por fila; es la API del fabricante o la mediana de proveedores de pago, no la ruta gratis.

## Más detalles

Proveedor de cada medida: la tabla de AA no lo indica. Su metodología (https://artificialanalysis.ai/methodology/performance-benchmarking y https://artificialanalysis.ai/methodology) dice que la velocidad se mide en el mismo punto de acceso que el precio que muestra, y que ese precio es el de la API del propio fabricante o la mediana entre proveedores. Nunca es la ruta gratis de OpenRouter ni la de Ollama Cloud: por ahí puede ir más lento (supuesto, no medido). El corte de índice 20 deja fuera modelos rapidísimos que casi no sirven: Celeris-1 1442,8 t/s (índice 6,3), Mercury 2.5 776,4 (12,3), Nemotron 3.5 Lightning 298,9 (12,9, gratis en OpenRouter), gpt-oss-20b 296,1 (10,0, gratis en Ollama Cloud), gpt-oss-120b 249,5 (10,2, gratis en Ollama Cloud). AA cuenta cada nivel de razonamiento como una fila. Todas las cifras se leyeron de la tabla de AA el 18-10; las de K2 Horizon, Gemini 3.5 Flash-Lite, Nemotron 3.5 Super VL, DeepSeek V4.1 Flash, Muse Spark 1.3, Ling 3.1 Flash y DeepSeek V4 Flash Vision coinciden con el informe L11 y su verificación. Solo mide rapidez, no calidad: mira el índice de cada fila. Lo gratis de OpenRouter y de Ollama Cloud puede guardar o usar para entrenar lo que escribes: no pegues claves, contraseñas ni código con secretos.

**Fuente:** [https://artificialanalysis.ai/leaderboards/models](https://artificialanalysis.ai/leaderboards/models) · **Fecha del dato:** 2026-10-18 · **Qué se mide:** Artificial Analysis, velocidad de salida: mediana de tokens por segundo después del primer token (carga de 10.000 tokens de entrada, mediana de las últimas 72 h, metodología de rendimiento v2.2.0). Solo entran modelos con Intelligence Index de AA de 20 o más. · **Independiente del fabricante:** sí
