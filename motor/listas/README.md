# Listas de modelos: índice

Fecha de los datos: 18-10-2026.

## Conclusión

- Si se te acaban los créditos de Claude, empieza por **[gratis-hoy](gratis-hoy.md)**: el mejor gratis hoy es Beam 1.0 por Ollama Cloud, seguido de Nemotron 3 Ultra (por Ollama Cloud u OpenRouter). Inkling Small e Inkling saldrían segundos, pero OpenRouter solo los deja usar desde apps de su lista: con el router dan 403 (medido el 18-10) y están fuera de los niveles.
- Ningún gratis se acerca a Opus 5.5 trabajando como agente (0-3 % frente a 59,6 % en tareas de terminal). Los fuertes que no son de Anthropic son de pago.
- El panel y el router eligen modelo con estas listas: el nivel difícil, medio o rápido de `../catalogo.json` sale de aquí.

## Las 12 listas

Cada lista va de mejor a peor y dice de dónde sale cada número (enlace, fecha y si lo mide alguien independiente).

| Lista | Título | Para qué | Abrir |
|---|---|---|---|
| `codigo-agentes` | Programar como agente: arreglar código real, usar la terminal y las herramientas | qué modelo programa mejor como agente: abrir archivos, usar la terminal y terminar la tarea. | [codigo-agentes.md](codigo-agentes.md) |
| `herramientas` | Llamar bien a herramientas y funciones (lo que Claude Code necesita) | qué modelo llama mejor a herramientas sin equivocarse, que es lo que Claude Code pide en cada paso. | [herramientas.md](herramientas.md) |
| `razonamiento` | Razonar y ciencia difícil | preguntas difíciles de ciencia, matemáticas o lógica. | [razonamiento.md](razonamiento.md) |
| `conocimiento-general` | Inteligencia general | la nota media para todo, cuando no sabes qué tarea viene. | [conocimiento-general.md](conocimiento-general.md) |
| `contexto-largo` | Contexto largo: no perder el hilo con documentos enormes | no perder el hilo con muchos archivos o documentos largos. | [contexto-largo.md](contexto-largo.md) |
| `clase-opus` | Los más cercanos a Opus 5.5 que no son de Anthropic | los 12 modelos de otras empresas más cercanos a Opus 5.5 y si puedes usarlos. | [clase-opus.md](clase-opus.md) |
| `espanol` | Español y otros idiomas | quién escribe y entiende mejor el español, según votos a ciegas de personas. | [espanol.md](espanol.md) |
| `escritura` | Escribir bien y conversar | quién redacta mejor: cuentos, guiones y textos agradables de leer. | [escritura.md](escritura.md) |
| `vision` | Entender imágenes | quién entiende mejor fotos, capturas de pantalla, gráficos y documentos. | [vision.md](vision.md) |
| `velocidad` | Rapidez al contestar | quién escribe la respuesta más rápido. | [velocidad.md](velocidad.md) |
| `precio-valor` | Más barato por calidad | lo más barato por calidad: primero lo gratis, luego lo de pago barato. | [precio-valor.md](precio-valor.md) |
| `gratis-hoy` | Los mejores modelos GRATIS que puedes usar HOY para trabajar como agente de código | los gratis que puedes usar HOY con tus claves para trabajar como agente de código, de mejor a peor. | [gratis-hoy.md](gratis-hoy.md) |

## Otras tres listas

- **[sin_api.md](sin_api.md)** (datos en [sin_api.json](sin_api.json)): qué claves tienes, cuáles te faltan, qué modelos te darían y cómo conseguirlas. También qué es solo de pago y qué solo funciona dentro de su propia app (opencode, Codex).
- **[mapa_gratis.json](mapa_gratis.json)**: para cada modelo, todas las vías donde es gratis (OpenRouter, Ollama Cloud, opencode, otras webs), con su id, contexto, si acepta herramientas y si tú lo puedes usar ya (`usable_ahora`). Es un archivo de datos, sin versión para leer.
- **[categorias.json](categorias.json)**: las 12 listas juntas en un solo archivo; de ahí sale el orden de los niveles de `../catalogo.json` (cada modelo dice en `fuente` qué lista y puesto lo justifica).

## Cómo leer «gratis_ahora»

En `categorias.json` cada fila tiene un campo `gratis_ahora`. En los .md es la columna «Dónde es gratis hoy».

- **Vacío:** hoy no hay vía gratis que el router pueda usar con tus claves. Puede ser de pago, o gratis solo dentro de otra app (opencode o Codex); la nota de la fila lo dice.
- **Con datos:** cada vía trae `via` (openrouter u ollama-cloud), `id` (el nombre exacto del modelo en ese sitio), `limites` (cuánto puedes usarlo) y `verificado`.
- **verificado = probado-18-10:** se le hizo una llamada con tu clave ese día y respondió (por OpenRouter: Nemotron 3 Super, Nemotron 3 Ultra, 3.5 Super VL, 3 Nano Omni y North Mini Code; por Ollama Cloud: los 7). **429-18-10:** se le llamó y dio 429, límite pasajero (Gemma 4 31B por OpenRouter). **403-18-10:** se le llamó y dio 403 (Inkling Small por OpenRouter, a las 19:38); el router salta al siguiente. **docs:** sale en la lista pública del proveedor, pero no consta llamada de prueba. **no-listado-18-10** (solo en mapa_gratis.json): ya no sale en la lista pública de su proveedor.
- **en_catalogo:** el alias para elegirlo en el panel o pedirlo como `libre/<alias>`. Si tiene dos vías, se pone la que va antes en los niveles.

## Auditoría

El 18-10 un revisor comprobó las cifras contra las fuentes primarias y corrigió lo que fallaba; el detalle está en **[_auditoria.json](_auditoria.json)**.

## Ojo con tus datos

Los modelos gratis de OpenRouter y de Ollama Cloud pueden guardar o usar para entrenar lo que les envías. Trabajas con código y claves: **no les pegues claves, contraseñas, tokens ni datos de tus cuentas**.
