# Cómo conseguir tus propias claves gratis

Este repo **no trae ninguna clave**. Cada persona saca las suyas, gratis, y las guarda en su PC.
Con una sola clave ya funciona; con varias, el router tiene más respaldo cuando un modelo se agota.

Datos revisados el 10-12-2026. Los planes gratis cambian a menudo: mira la página del proveedor antes de fiarte de los límites.

## Dónde van las claves

Archivo: `~/.modelos-libres/claves.json` (en Windows, `C:\Users\<tu-usuario>\.modelos-libres\claves.json`).
`instalar.py` lo crea vacío. Ábrelo tú con el Bloc de notas y pega cada clave entre las comillas:

```json
{
  "nvidia": "nvapi-...",
  "gemini": "AIza...",
  "zai": "",
  "openrouter": "",
  "ollama": "",
  "freeai": ""
}
```

Deja vacías las que no tengas. En vez del archivo puedes usar variables de entorno (el router solo acepta nombres que acaben en `_API_KEY`):
`NVIDIA_API_KEY`, `GEMINI_API_KEY`, `ZAI_API_KEY`, `OPENROUTER_API_KEY`, `FREEAI_API_KEY`.

**Reglas:**
- Nunca pegues una clave en el chat de Claude ni en un encargo a opencode o freebuff.
- Nunca la guardes dentro de una carpeta de proyecto ni la subas a GitHub (el `.gitignore` de este repo ya ignora `claves.json`).
- Si una clave se filtra, bórrala en la web del proveedor y crea otra.

## Proveedores

| Proveedor | Dónde se saca la clave | Gratis | Campo en `claves.json` |
|---|---|---|---|
| NVIDIA (build.nvidia.com) | https://build.nvidia.com/settings/api-keys | Sí, sin tarjeta; límite por minuto bajo (unos 5-10 peticiones/min según guías) | `nvidia` |
| Google Gemini (AI Studio) | https://aistudio.google.com/apikey | Sí, sin tarjeta, en los modelos Flash; con límite de peticiones | `gemini` |
| Z.ai (GLM) | https://z.ai/manage-apikey/apikey-list | Modelos GLM «Flash» gratis; límites no publicados con detalle | `zai` |
| OpenRouter | https://openrouter.ai/keys | Modelos `:free`: 50 peticiones/día sin saldo (1.000/día si alguna vez cargas 10 $) | `openrouter` |
| Ollama Cloud | https://ollama.com/settings/keys | Cambia a menudo: en oct-2026 varios modelos cloud iban gratis con límites no publicados; hoy su web anuncia pago por uso. Compruébalo en https://ollama.com/pricing | `ollama` |
| free.ai | https://free.ai/signup/ | Cupo pequeño (unos 30.000 tokens/día), con correo confirmado | `freeai` |
| OVH AI Endpoints | no hace falta clave | Sin clave: unas 2 peticiones/min por IP y modelo | (ninguno) |

Orden recomendado para empezar: **NVIDIA + Gemini** (las dos sin tarjeta y con los modelos que el catálogo pone primero). OVH funciona sin hacer nada.

## Paso a paso (NVIDIA, el más útil)

1. Entra en https://build.nvidia.com y crea una cuenta (correo o Google).
2. Ve a https://build.nvidia.com/settings/api-keys y pulsa para generar una clave. Empieza por `nvapi-`.
3. Cópiala y pégala en `claves.json`, campo `nvidia`. Guarda el archivo.

## Paso a paso (Gemini)

1. Entra en https://aistudio.google.com/apikey con tu cuenta de Google.
2. «Create API key». Empieza por `AIza`.
3. Pégala en el campo `gemini`.

## Comprobar que funcionan

Con el router en marcha (se arranca solo al abrir `/modelos` o con `claude-libre`):

```
python ~/modelos-libres/router/sondear.py
```

Prueba cada modelo del catálogo (respuesta y llamada a herramienta) y dice cuál responde. Cada prueba de un modelo de OpenRouter gasta 2 de tus 50 peticiones del día.

## Añadir otro proveedor

Cualquier API compatible con OpenAI (`/v1/chat/completions`) o con Anthropic (`/v1/messages`) se añade en `~/modelos-libres/catalogo.json`:
un bloque en `proveedores` (url `https`, `formato`, `auth`, y `clave` con `env` y `claves_json`) y sus modelos en `modelos` y `niveles`. El router lo recarga solo.

## Las cuentas de opencode y freebuff

Esas dos apps **no** usan `claves.json`: cada una tiene su propio inicio de sesión. Ver [OPENCODE-FREEBUFF.md](OPENCODE-FREEBUFF.md).

## Privacidad

Los planes gratis pueden guardar lo que envías y usarlo para entrenar. El router quita antes de enviar el bloque de git y el correo que añade Claude Code, y cualquier término que pongas en la variable de entorno `MODELOS_LIBRES_PRIVADO` (separados por comas, por ejemplo tu correo y tu usuario). Aun así: **no mandes a los modelos gratis nada que no publicarías**.
