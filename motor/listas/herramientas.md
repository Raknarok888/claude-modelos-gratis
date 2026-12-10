# Llamar bien a herramientas y funciones (lo que Claude Code necesita)

**Para qué sirve:** Para saber qué modelo usa bien las herramientas (leer archivos, buscar, llamar a programas) sin equivocarse de nombre ni de datos, que es lo que Claude Code le pide en cada paso.

Datos del 17-09-2026 (filas más nuevas de la tabla; leída el 18-10-2026) · Anthropic como referencia: Claude Fable 5.1: 87,2 %; Claude Opus 5 (xhigh): 85,8 %. Opus 5.5 no aparece en esta tabla.

| Puesto | Modelo | Nota | Dónde es gratis hoy |
|---|---|---|---|
| 1 | Muse Spark 1.1 (Meta) | 88,1 % | De pago (OpenRouter) |
| 2 | Qwen3.8 2.4T A95B (Alibaba) | 84,5 % | De pago (OpenRouter) |
| 3 | GLM-5.3 (Z.ai) | 84,2 % | De pago (OpenRouter) |
| 4 | Gemini 3.5 Flash (Google) | 83,6 % | De pago (OpenRouter) |
| 5 | Kimi K3 (Moonshot AI) | 82,3 % | De pago (OpenRouter) |
| 6 | Muse Spark (Meta) | 82,2 % | Sin vía conocida |
| 7 | GPT-5.6 Sol (OpenAI) | 81,8 % | De pago (OpenRouter) |
| 8 | Inkling Small (Thinking Machines) | 79,2 % | No por el router: OpenRouter solo desde apps de su lista |
| 9 | Gemini 3.1 Pro Preview (Google) | 78,2 % | De pago (OpenRouter) |
| 10 | GLM-5.2 (Z.ai) | 77,8 % | De pago (OpenRouter) |
| 11 | Inkling (Thinking Machines) | 76,0 % | No por el router: OpenRouter solo desde apps de su lista |
| 12 | GLM-5.1 (Z.ai) | 75,6 % | De pago (OpenRouter) |

## Cómo leerla

- Aquí los gratis salen bien: Inkling Small (79,2 %) e Inkling (76,0 %), que OpenRouter solo deja usar desde apps de su lista (no por el router), quedan a 9 y 12 puntos del primero (88,1 %).
- Es la mejor noticia para usar un gratis como agente, pero saber llamar herramientas no es lo mismo que terminar tareas largas (mira la lista de programar como agente).
- El texto de la página dice «Updated April 8, 2026», pero cada fila trae su fecha de alta: las más nuevas son del 17-09-2026.
- Nemotron 3 Ultra, gratis con tus claves, también tiene cifra aquí: 63,1 % (puesto 26 de la tabla completa).

## Qué se dejó fuera y por qué

Son los 12 primeros que no son de Anthropic, sin recortes. Fecha: el texto de la página dice 'Updated April 8, 2026', pero cada fila de la tabla trae su fecha de alta y las más nuevas (Qwen3.8 2.4T, GLM-5.3 y Nemotron 3 Ultra) son del 17-09-2026; tabla leída el 18-10-2026. Justo debajo del 12.º: GPT-5.5 75,3 % (de pago). Nemotron 3 Ultra, gratis con tus claves, saca 63,1 % (puesto 26 de la tabla completa). Scale mide por su cuenta, pero Meta invirtió fuerte en Scale AI en 2025 (dato de prensa, no comprobado en este trabajo) y el primero de la lista es de Meta. Otras pruebas de herramientas (BFCL, tau2-bench) están paradas o ya no miden los modelos de 2026.

## Notas por modelo

- **Muse Spark 1.1:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 1,25 / 4,25 USD por millón de tokens (entrada / salida).
- **Qwen3.8 2.4T A95B:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 2 / 6 USD por millón de tokens (entrada / salida). Es de la familia Qwen, que nombraste. Pesos abiertos.
- **GLM-5.3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,079 / 1,4 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402. Su hermano GLM-5.3-Flash es gratis dentro de opencode.
- **Gemini 3.5 Flash:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 1,5 / 9 USD por millón de tokens (entrada / salida). Es de la familia Gemini, que nombraste. La capa gratis de Google AI Studio lista otros Gemini Flash, no este; tampoco tienes clave.
- **Kimi K3:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,249 / 11,936 USD por millón de tokens (entrada / salida). Es de la familia Kimi, que nombraste. En Ollama Cloud gratis da 402. Licencia propia con límites comerciales. Scale lo midió con esfuerzo max.
- **Muse Spark:** Para ti hoy: no lo puedes usar (no está en OpenRouter y no se encontró otra vía). En OpenRouter están las versiones 1.1, 1.2 y 1.3, no esta.
- **GPT-5.6 Sol:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 4 / 20 USD por millón de tokens (entrada / salida). Es de la familia GPT (ChatGPT), que nombraste.
- **Inkling Small:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto.
- **Gemini 3.1 Pro Preview:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 2 / 12 USD por millón de tokens (entrada / salida). Es de la familia Gemini, que nombraste.
- **GLM-5.2:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,62 / 2,42 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste. En Ollama Cloud gratis da 402.
- **Inkling:** Para ti hoy: no por el router; OpenRouter solo lo deja usar desde apps de su lista (403 medido el 18-10). En OpenRouter gratis admite 1.048.576 tokens de contexto. Scale lo midió con esfuerzo xHigh; en OpenRouter gratis no se sabe con cuál responde.
- **GLM-5.1:** Para ti hoy: solo de pago (tu clave de OpenRouter sirve si cargas saldo). Precio en OpenRouter: 0,966 / 3,036 USD por millón de tokens (entrada / salida). Es de la familia GLM, que nombraste; versión anterior a GLM-5.2 y GLM-5.3, que salen más arriba. En la tabla de Scale figura como glm-5p1. Pesos abiertos (licencia MIT según LMArena).

## Fuente

- Prueba: MCP-Atlas de Scale AI, % de tareas aprobadas sobre sus 1.000 tareas (500 públicas y 500 privadas) con 36 servidores MCP reales; método de abril de 2026, máximo 100 llamadas por tarea
- Enlace: https://labs.scale.com/leaderboard/mcp_atlas
- Fecha del dato: 2026-09-17
- ¿Independiente?: sí (la mide un tercero, no el fabricante)
- 'Puesto' es el puesto dentro de esta lista, no en la tabla completa de la fuente.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar lo que les envías para entrenar. No les pases claves, contraseñas ni datos de tus cuentas.
