# Modelos gratis por tarea

> **26-10-2026:** retirados del catálogo los 24 modelos que no sirven (OpenRouter salvo dots3-note, todo Ollama, DeepSeek V4.1 por NVIDIA, Gemini 3.8 Flash, GLM-4.7-Flash) y 16 vías de opencode. Lista viva y porqué: `~/.claude/skills/free/references/modelos.md`; motivo de cada retirado y cómo volver: `listas/retirados-2026-10-26.json`. Las tablas de abajo son históricas.

## Mapa medido el 22-10-2026 (manda sobre las tablas viejas de abajo)

Banco propio `bench/banco.py`: 6 tareas de código con tests ocultos (intervalos, evaluador de expresiones sin eval,
ventana mínima O(n), base de datos con transacciones anidadas, arreglar un bug, orden topológico) y 7 de razonamiento
con respuesta exacta (probabilidad condicionada, caballeros y bribones, ceros de 2026!, horas, inclusión-exclusión,
Bayes, profit factor). Tests validados con soluciones de referencia. Resultados: `bench/resultados_2026-10-22.json`.
«Respondió» mide disponibilidad hoy; «de las respondidas» mide capacidad.

| Modelo | Código | Razonar | Respondió | s/petición | Cuota | Lectura |
|---|---|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | 6/6 | 7/7 | 13/13 | 2 | 15/min, 500/día | El mejor para agentes: acierta y es 10× más rápido |
| Qwen3.5-397B (OVH) | 6/6 | 7/7 | 13/13 | 28 | 2/min por modelo | Igual de bueno, pero la cuota ahoga a un agente: para preguntas sueltas difíciles |
| Nemotron 3 Ultra (NVIDIA) | 6/6 | 6/7 | 12/13 | 22 | ~40/min | El caballo de tiro de los agentes (143 peticiones hoy sin caerse) |
| Qwen3.6-27B (OVH) | 5/6 | 7/7 | 13/13 | 53 | 2/min | Bueno y lento |
| Qwen3.8-27B (OVH) | 4/6 | 7/7 | 13/13 | 43 | 2/min | Razona bien, código flojo |
| GLM-4.7-Flash (Z.ai) | 4/5 | 7/7 | 12/13 | 61 | 1 a la vez | Reserva lenta |
| dots-3-note (OpenRouter) | 2/3 | 3/3 | 6/6 | 9 | 50/día compartidas | Bueno, cuota mínima; caduca 31-12 |
| Ollama (beam, gemma4, gpt-oss, nemotron) | 2-3 de 2-3 | sin respuesta | 2-3/13 | 20-42 | 1 a la vez; hoy 400/429 | Aciertan lo que contestan, pero hoy casi no contestan |
| GLM-5.3 (NVIDIA) | sin medir | sin medir | 0/13 (429) | — | agotado hoy | Público: el mejor abierto en código-agente; re-medir |
| Gemini 3.8 Flash | 1/1 resp. | 1/1 resp. | 2/6 | 86 | 20/día (agotado) | Público: el mejor razonador (HLE 47,8 % medido por AA); solo para lo más difícil |
| DeepSeek V4.1 Flash (NVIDIA) | — | 2/2 resp. | 2/13 (400) | 300 | — | No sirve por el router hoy (400) |
| North mini code, Laguna S, Lightning, Xing 4 | 0-2 de 3 | 0-2 de 3 | 2-3/6 | 22-118 | 50/día compartidas | Descartados: flojos o caídos |

Calidad como agente (no solo una respuesta), visto hoy: los constructores servidos sobre todo por Nemotron 3 Ultra y
Qwen3.5-397B escribieron bien `largo_plazo.py` y `seleccion.py` con tests; pero uno corrió el medidor sin `--libre`
(error de criterio, no de código), un Explore del nivel medio devolvió un resumen genérico en vez de las firmas pedidas
y un abogado del nivel razonar no verificó fuentes. Regla: lo gratis escribe código acotado con tests; el hilo verifica.

### Lista de preferencia (no pensarlo cada vez; ya está en `catalogo.json`)

| Complejidad de la tarea | Primero | Después | Por qué |
|---|---|---|---|
| Código de varios archivos (constructor) | Nemotron 3 Ultra | Gemini 3.5 Flash-Lite → GLM-5.3 → Qwen3.5-397B | Cuota alta y 6/6; Flash-Lite si se agota |
| Revisar, juzgar, abogado (razonar) | Gemini 3.5 Flash-Lite | Gemini 3.8 Flash → GLM-5.3 → Nemotron 3 Ultra | Distinto del constructor: quien construye no juzga |
| Una pregunta muy difícil (dificil, pocas peticiones) | Gemini 3.8 Flash | Qwen3.5-397B → GLM-5.3 | Los mejores razonadores; su cuota no aguanta un agente |
| Investigar con contexto largo | Nemotron 3 Ultra (1M) | Gemini 3.5 Flash-Lite (1M) → GLM-5.3 | Contexto y cuota |
| Leer y resumir (Explore, medio) | Gemini 3.5 Flash-Lite | Nemotron 3 Ultra → GLM-4.7-Flash | Rápido |
| Mecánico (rapido) | Gemini 3.5 Flash-Lite | GLM-4.7-Flash → Nemotron 3 Ultra | Rápido |
| Dinero, credenciales, datos de brokers, LSE en bruto | Claude (modo free apagado) | — | Nada privado a los gratis |
| Lógica de medición (medidor, sesgos, sin mirar el futuro) | Claude en el hilo | — | Los gratis aciertan el código y fallan el criterio |

Re-medir: `python bench/banco.py --solo <alias>` (o `--reintentar`) cuando GLM-5.3, Gemini 3.8 Flash u Ollama vuelvan.

---

## Tablas del 18-19/10/2026 (históricas)

Qué modelo gratis conviene para cada tarea, en orden de prioridad. Datos MEDIDOS por nosotros el 18-19/10/2026 y PUBLICADOS por Artificial Analysis, LMArena y proveedores.

---

## Código

Para programar como agente: arreglar código real, usar la terminal y las herramientas.

| # | Modelo | Proveedor | Nota (Terminal-Bench 4.0) | Contexto | Velocidad | Cuota | Por qué |
|---|--------|-----------|---------------------------|----------|-----------|-------|---------|
| 1 | GLM-5.3 | NVIDIA | 41,9 % PUBLICADO 18-10 | 200k MEDIDO 19-10 | ~30 s/req MEDIDO 19-10 | ~40 RPM, 10k RPD PUBLICADO 18-10 | Líder abierto en código-agente |
| 2 | Qwen3.5-397B | OVH | sin dato | 262k MEDIDO 19-10 | sin dato | 2 req/min/IP PUBLICADO 19-10 | Qwen grande sin clave |
| 3 | Gemini 3.8 Flash | Google | sin dato | 1M PUBLICADO 18-10 | 23 s/140k MEDIDO 19-10 | 20/día PUBLICADO 18-10 | Contexto enorme, herramientas |
| 4 | Beam 1.0 | Ollama | 3,0 % PUBLICADO 18-10 | 1M PUBLICADO 18-10 | 303 t/s PUBLICADO 18-10 | sin publicar PUBLICADO 18-10 | Mejor gratis en Ollama |
| 5 | Nemotron 3 Ultra | Ollama/OpenRouter | 0,5 % PUBLICADO 18-10 | 262k-1M PUBLICADO 18-10 | 9 s/140k MEDIDO 19-10 | 50/día PUBLICADO 18-10 | Básico para snippets |

---

## Razonar y revisar

Preguntas difíciles de ciencia, matemáticas, lógica o revisión de planes.

| # | Modelo | Proveedor | Nota (HLE) | Contexto | Velocidad | Cuota | Por qué |
|---|--------|-----------|------------|----------|-----------|-------|---------|
| 1 | Gemini 3.8 Flash | Google | 47,8 % PUBLICADO 18-10 | 1M PUBLICADO 18-10 | 23 s/140k MEDIDO 19-10 | 20/día PUBLICADO 18-10 | Líder gratis en HLE |
| 2 | GLM-5.3 | NVIDIA | sin dato | 200k MEDIDO 19-10 | ~30 s/req MEDIDO 19-10 | ~40 RPM PUBLICADO 18-10 | Buen razonador medido |
| 3 | Nemotron 3 Ultra | NVIDIA | 28,4 % PUBLICADO 18-10 | 200k MEDIDO 19-10 | 9 s/140k MEDIDO 19-10 | 10k RPD PUBLICADO 18-10 | Tercero en HLE gratis |
| 4 | Beam 1.0 | Ollama | 34,7 % PUBLICADO 18-10 | 1M PUBLICADO 18-10 | 303 t/s PUBLICADO 18-10 | sin publicar | Cuarto, rápido |
| 5 | Nemotron 3 Super | OpenRouter/Ollama | 30,7 % PUBLICADO 18-10 | 262k PUBLICADO 18-10 | 409 t/s PUBLICADO 18-10 | 50/día PUBLICADO 18-10 | Rápido y gratis |

---

## Investigar

Tareas que piden contexto largo, herramientas y cuota sostenible.

| # | Modelo | Proveedor | Nota (AA-LCR) | Contexto | Velocidad | Cuota | Por qué |
|---|--------|-----------|---------------|----------|-----------|-------|---------|
| 1 | Gemini 3.8 Flash | Google | 84,0 % PUBLICADO 18-10 | 1M PUBLICADO 18-10 | 23 s/140k MEDIDO 19-10 | 20/día PUBLICADO 18-10 | Mejor equilibrio LCR+ventana |
| 2 | GLM-5.3 | NVIDIA | sin dato | 200k MEDIDO 19-10 | ~30 s/req MEDIDO 19-10 | 10k RPD PUBLICADO 18-10 | Llamó herramientas con 140k-190k |
| 3 | Nemotron 3 Ultra | NVIDIA | 79,3 % PUBLICADO 18-10 | 200k MEDIDO 19-10 | 9 s/140k MEDIDO 19-10 | 10k RPD PUBLICADO 18-10 | Contexto 1M+herramientas 63% |
| 4 | GLM-4.7-Flash | Z.ai | 80,0 % PUBLICADO 18-10 | 200k PUBLICADO 18-10 | 34 s/140k MEDIDO 19-10 | gratis PUBLICADO 18-10 | Buen LCR, cuota Z.ai |
| 5 | Gemma 4 31B | Ollama | 69,7 % PUBLICADO 18-10 | 262k PUBLICADO 18-10 | sin dato | sin publicar | Respaldo en Ollama |

---

## Rápido y mecánico

Tareas sencillas, contar, listar, localizar archivos.

| # | Modelo | Proveedor | Índice AA | Contexto | Velocidad | Cuota | Por qué |
|---|--------|-----------|-----------|----------|-----------|-------|---------|
| 1 | gpt-oss-120b | Ollama | 11,6 PUBLICADO 18-10 | 131k MEDIDO 18-10 | 249 t/s PUBLICADO 18-10 | sin publicar | Rápido, llamó herramientas |
| 2 | Nemotron 3 Ultra | NVIDIA | 22,9 PUBLICADO 18-10 | 200k MEDIDO 19-10 | 9 s/140k MEDIDO 19-10 | 10k RPD PUBLICADO 18-10 | Rápido y capaz |
| 3 | Nemotron 3 Nano | Ollama | sin dato | 262k PUBLICADO 18-10 | 252 t/s PUBLICADO 18-10 | sin publicar | Pequeño (3B), rápido |
| 4 | GLM-4.7-Flash | Z.ai | sin dato | 200k PUBLICADO 18-10 | 34 s/140k MEDIDO 19-10 | gratis PUBLICADO 18-10 | Rápido para su tamaño |
| 5 | Gemini 3.5 Flash-Lite | Google | sin dato | 1M PUBLICADO 18-10 | 72 s/140k MEDIDO 19-10 | 500/día PUBLICADO 18-10 | Lento pero gran ventana |

---

## Plan

**Opus en el hilo, Fable solo si es grande, nunca un gratis.**

Los modelos gratis no tienen la fiabilidad necesaria para planificar misiones o proyectos de varios pasos. El plan lo escribe:
- **Opus (hilo Claude)** para tareas normales (≤7 lecturas, sin dinero real).
- **Fable (hilo Claude)** solo si es grande: misión, dinero/cuentas reales, varios sistemas/repos, un intento que ya falló, o 8+ tareas.

---

## Modelos fuera y por qué

| Modelo | Razón |
|--------|-------|
| Gemini Pro (2.5, 3.1) | Sin cuota gratis (404/429) PUBLICADO 19-10 |
| GLM-5.3-Flash | «Insufficient balance» en Z.ai, no es gratis MEDIDO 19-10 |
| Kimi K2.6/K3 | 404 en NVIDIA, 402 en Ollama MEDIDO 19-10 |
| DeepSeek V4.1 Flash | Demasiado lento (154-180 s) MEDIDO 19-10 |
| inkling / inkling-small | Vetados: OpenRouter solo para apps de su lista (403) MEDIDO 18-10 |

---

## Privacidad por proveedor

| Proveedor | Privacidad en una línea |
|-----------|-------------------------|
| NVIDIA Build | Solo evaluar; 3.3(iv) puede usar contenido para mejorar modelos sin identificar PUBLICADO 18-10 |
| Google AI Studio | Plan gratis usa datos para mejorar productos PUBLICADO 18-10 |
| Z.ai | Sin declaración pública verificada |
| Ollama Cloud | Sin declaración pública; puede registrar prompts SUPUESTO 18-10 |
| OpenRouter :free | Puede registrar o usar prompts; política no confirmada PUBLICADO 18-10 |
| OVH AI Endpoints | «Data is not stored or shared» PUBLICADO 19-10 |

---

## Cómo cambiar el orden

Edita `niveles` en `__MOTOR__\catalogo.json`. El router lo relee solo al reiniciar.

Para añadir un modelo:
1. Añade su entrada en `modelos` con `proveedor`, `id`, `ctx`, `razona`, `fuente` y `por_que`.
2. Pon su alias en el nivel que corresponda (`codigo`, `razonar`, `investigar`, `rapido`, `medio`, `dificil`).
3. Ejecuta `python router/sondear.py` para verificar que responde.

---

**Fuentes:**
- Artificial Analysis 18-10: `__MOTOR__\listas\codigo-agentes.md`, `razonamiento.md`, `herramientas.md`, `contexto-largo.md`, `velocidad.md` (fuente original: https://artificialanalysis.ai/leaderboards/models)
- Cuotas PUBLICADO 18-10: `__HOME__\trabajos\2026-10-19-free-modelos-por-tarea\NOTAS.md`
- Orden vivo: `__MOTOR__\catalogo.json` (clave `niveles`)