# Qué modelo gratis para cada tarea (26-10-2026)

El orden que manda es la clave `niveles` de `__MOTOR__\catalogo.json`, con
`config.orden` en `fiable`, que respeta ese orden tal cual. El router relee el archivo solo cuando cambia. Esta página
explica el porqué. Lo vivo lo dan `free.py niveles`, `modo_free estado` y `router/fallos.py`.

- **MEDIDO:** probado por nosotros con las claves del usuario, en `~/.modelos-libres/peticiones.jsonl`, en `sondear.py`, en
  `oc.py probar` o con una petición con herramienta por el router.
- **PUBLICADO:** nota de Artificial Analysis en `listas/*.md`, cada una con su enlace de fuente.

Ningún gratis se acerca a Claude programando como agente. En Terminal-Bench Hard, Sonnet 5.5 saca 63,6 % y Opus 5.5
59,6 %; el mejor gratis, GLM-5.3, saca 41,9 % (PUBLICADO). Por eso el hilo verifica siempre lo que entregan.

## Los que quedan (26-10)

Criterio del usuario, 25-26/10: los que no fallan van primero; los que fallan, fuera; los que fallan poco se usan menos,
salvo que sean potentes de código. Aciertos sobre los intentos de 7 días (MEDIDO); entre paréntesis, los de 2 días.

| Modelo (alias) | Aciertos | Latencia del acierto | Herramientas | Nota | Para qué |
|---|---|---|---|---|---|
| nemotron-ultra-nvidia | 79 % (96 %) | 5 s, p90 28 s | sí | código 0,5 %; contexto largo 79,3 % (PUBLICADO) | caballo de tiro de agentes; 1M de contexto |
| glm53-nvidia | 79 % (98 %) | 15 s, p90 61 s | sí (33 s) | Terminal-Bench 41,9 %, HLE 42,3 % (PUBLICADO) | el más potente en código; sus fallos son cortes de 200 s |
| gemini35-flash-lite | 72 % (90 %) | 2 s | sí | banco propio 13/13 (MEDIDO 22-10) | rápido; juez y tareas mecánicas; cuota 15/min y 500/día |
| qwen36-27b-ovh | 77 % | 23 s | sí | banco 12/13 | reserva buena y lenta; OVH sin clave, 2/min |
| qwen35-397b-ovh | 52 % | 7 s | sí | banco 13/13 | fuerte, pero casi todo lo que falla es 429 por su cuota de 2/min (fallo de ~1 s) |
| qwen38-27b-ovh | 55 % | 41 s | sin probar | banco 11/13, código flojo | fuera de los niveles: solo fijándolo a mano |
| dots3-note | 75 % (6 de 8) | 9 s | sí | banco 5/6 | último de `dificil`; cuota compartida de OpenRouter, 50/día; caduca el 31-12 |

## Orden por nivel

| Nivel | Orden | Por qué |
|---|---|---|
| `codigo` | nemotron-ultra-nvidia → glm53-nvidia → gemini35-flash-lite → qwen36 → qwen35 | los dos potentes de código arriba aunque fallen ~20 % por 429 suelto |
| `razonar` | gemini35-flash-lite → glm53 → nemotron-ultra → qwen36 → qwen35 | empieza por otro modelo que `codigo`: quien construye no juzga |
| `dificil` | glm53-nvidia → qwen35 → nemotron-ultra → flash-lite → qwen36 → dots3-note | los mejores razonadores que responden |
| `investigar` | nemotron-ultra-nvidia → flash-lite → glm53 → qwen36 | contexto de 1M y cuota |
| `medio` | gemini35-flash-lite → nemotron-ultra → glm53 → qwen36 | rápido |
| `rapido` | gemini35-flash-lite → nemotron-ultra → glm53 | rápido |

Los dos NVIDIA comparten proveedor: si NVIDIA cae, quedan Flash-Lite y los Qwen de OVH.

## opencode y freebuff

- **opencode:** quedan solo las vías que van con las claves del router: `nvidia/z-ai/glm-5.3` (45 s),
  `nvidia/nvidia/nemotron-3-ultra-550b-a55b` (4 s) y `google/gemini-3.5-flash-lite` (10 s), medidos con `oc.py probar`
  el 26-10.
- **freebuff:** sus 7 modelos siguen sin tocar; van por horas, no por cuota del router. Ver la sección Freebuff de
  `SKILL.md`.

## Retirados el 26-10

El motivo de cada uno, su entrada completa del catálogo y cómo volver a ponerlo están en
`__MOTOR__\listas\retirados-2026-10-26.json`. Copias enteras en `*.antes-2026-10-26`.

- **OpenRouter, 14 (todos menos dots3-note):**
  - Los `:free` comparten una sola cuota de 50 peticiones al día, que estaba agotada el 25-10.
  - inkling e inkling-small dan permission_error. nemotron-super da 404 y nemotron-super-vl da 400.
  - lightning, laguna-s, xing4 y north-mini-code ya se habían descartado en el banco del 22-10.
  - gemma-31b, gemma-26b, laguna-xs y openrouter-free nunca respondieron.
  - Con 10 $ de crédito la cuota sube a 1.000 al día; eso es un pago, no es gratis.
- **Ollama Cloud, 7:** límite mensual agotado («you have reached your monthly …»), con 2-10 % de aciertos. Revisar al
  empezar noviembre.
- **DeepSeek V4.1 Flash por NVIDIA:** 89 % de cortes; por opencode da «plazo» a los 150 s.
- **Gemini 3.8 Flash:** 21 % de aciertos, con 503 «high demand» y cortes de 150 s.
- **GLM-4.7-Flash (Z.ai):** 32 % de aciertos; da «service may be temporarily overloaded».
- **opencode, 16:**
  - OpenCode Zen gratis da «Free usage limit reached … subscribe to OpenCode Go».
  - Las vías openrouter/* no tienen clave en opencode, y las ollama-cloud/* agotaron el límite mensual.

Antes del 26-10 ya estaban fuera: Gemini Pro 2.5 y 3.1 (sin cuota gratis), GLM-5.3-Flash de Z.ai («Insufficient
balance») y Kimi K2.6 de NVIDIA (404).

## Trampas de las herramientas de medir

- `sondear.py` marca OVH como «sin-clave», pero OVH no lleva clave y responde.
- Su columna de herramientas da «NO» a modelos que sí las usan por el router. Para eso vale una petición con
  herramienta a `libre/<alias>`.
- Una petición a un solo modelo cuyo proveedor está agotado puede acabar en Anthropic. Lo pide un alias suelto (no un
  nivel).

## Privacidad

- **NVIDIA (prueba gratis):** solo para evaluar; su cláusula 3.3 (iv) usa lo que envías para mejorar sus modelos.
- **Google AI Studio (gratis):** usa lo que envías para mejorar sus productos.
- **OVH sin clave:** «Data is not stored or shared», según OVH.
- **OpenRouter:** los `:free` pueden entrenar con los datos.

Por eso, en modo free, nada privado: ni claves, ni `.env`, ni datos de brokers, ni correo.

## Cómo cambiar el orden o devolver un modelo

1. Para cambiar el orden, edita `niveles.<nivel>` en `catalogo.json`. Es CRLF: guárdalo igual.
2. Para devolver un retirado, copia su `entrada` de `retirados-2026-10-26.json` a `modelos` y ponlo en un nivel.
3. Comprueba con `python tests\check_c12_niveles.py` y `python tests\check_potencia.py` en
   `__MOTOR__`. Si tocaste opencode, corre antes `python router\potencia.py`.
4. Para fijar un modelo solo por un rato, usa `/modelos fijar <nivel> <alias>`.
