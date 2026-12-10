#!/usr/bin/env python3
"""Driver de freebuff: hace tareas de código con el freebuff real, oculto en una ConPTY, sin ventana.

freebuff no tiene modo sin pantalla, así que se maneja como su TUI: se abre en una ConPTY oculta (pywinpty), la
pantalla se lee con pyte y se escribe con el teclado. Un proceso servidor separado (sin consola) hace el trabajo y
deja todo en ~/.freebuff/trabajos/<id>/ (estado.json, progreso.log, pantalla.txt, final.md).

Uso:
  python fb.py lanzar --cwd DIR (--archivo TAREA.md | --texto "...") [--modelo auto|"<Nombre>"] [--plazo-min 50]
  python fb.py esperar ID [--max-s 540]     progreso nuevo; acaba con «ESTADO: trabajando|hecho|plazo|parado|error»
  python fb.py parar ID                     cierre limpio (/end-session) y fin del servidor
  python fb.py estado [ID]                  JSON corto; sin ID abre freebuff, lee las horas que quedan y sale

Dependencias: python -m pip install --user pywinpty pyte (solo para abrir freebuff; el parseo es stdlib).
Los anuncios de freebuff no se tocan ni se quitan: simplemente no se copian al progreso.
"""
import argparse
import ctypes
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

# --- constantes

# Mejor primero. Los de pago nunca; los que cuestan más horas de las que quedan, tampoco.
ESCALERA = ["GLM 5.3 Flash", "DeepSeek V4.1 Flash", "Glyph Cluster", "MiMo v2.6 Flash Fast", "Solar Pro 4",
            "Nemotron 3.5 Lightning", "MiMo v2.6 Flash Slow"]
# Consola lateral: solo modelos medidos a 0 h de saldo (no gastan horas), de MÁS a MENOS potente (regla del usuario, 23-11; el
# orden de ESCALERA, con Solar Mini 4 el último). Medido el 28-10 con el saldo en 5 h antes y después: los cuatro responden
# y no gastan horas. Si uno falla o se acaba, se baja al siguiente. «GPT-6.1 Terra» NO: es Paid plan.
MODELOS_0H = ["Glyph Cluster", "Solar Pro 4", "Nemotron 3.5 Lightning", "Solar Mini 4"]
ESPERA_DEFECTO_S = 20   # si el aviso de cuota no dice cuánto esperar
ESPERA_TOPE_S = 120     # tope de una espera
CUENTA_S = 10           # cada cuánto se escribe la cuenta atrás en progreso.log
COLA_MAX_S = 15         # una cola de freebuff más larga que esto, con otro modelo de 0 h disponible, se abandona (medido 28-10
                        # y 29-10: el «about 28s» de freebuff miente; Nemotron tardó 4 min con #47 -> #17)
COLA_PUESTO_MAX = 10    # un puesto en la cola mayor que este se abandona al momento
ENFRIAR_S = 15 * 60     # un modelo con cola larga, saturación o cuota pasa al final del orden durante 15 min
MENSAJE_CONTINUAR = ("Continúa con la tarea anterior donde la dejaste (no empieces de cero ni repitas lo ya hecho). "
                     "Si ya la terminaste, da la respuesta final completa.")
PAGO = math.inf  # precio de un modelo «Paid plan»: no cabe en ninguna cantidad de horas

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000
FLAGS_SERVIDOR = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW

COLS, FILAS = 140, 200  # más filas que la pantalla grabada: se ve más historia
TECLAS = {"enter": "\r", "esc": "\x1b", "arriba": "\x1b[A", "abajo": "\x1b[B", "ctrl_u": "\x15"}
SONDEO_S = 2.0
FINALES = ("hecho", "plazo", "parado", "error")

CAJA = "╭╮╰╯│┌┐└┘├┤"
LOGO = set("█▀▄ ")
ADORNOS = ("Ad [Report", "Refer friends", "subdirectory of a git repo", "Switch to git root", "quick question",
           "esc not now", "Copy invite link", "for history · ? for help", "/model to change", "choose model",
           "Enter a coding task", "Add to the current task")
RUIDO = [re.compile(p) for p in (
    r"^working\.\.\.",              # barra de «trabajando»
    r"End session$",                # barra «1h left · 15.4K (6%) ✕ End session»
    r"^\d+[hm] left\b",
    r"^\[\d{1,2}:\d{2}\]$",         # hora del mensaje del usuario
    r"^(\.\.\.|…)",                 # línea superior de un bloque recortado: se repetiría en el progreso
    r"(^|\s)⎘$",                    # eco del mensaje del usuario
    r"^⎘ • ",                       # marca de fin de respuesta
    r"^[─━═\s]+$",
)]
MARCA_FIN = re.compile(r"⎘ • \d")


# --- funciones puras (las prueban tests/check_fb_parseo.py y tests/check_fb_escalera.py)

def _sin_barra(linea: str) -> str:
    """Quita la barra de desplazamiento de la derecha (█ ▄ ▀) y los espacios finales."""
    return re.sub(r"[█▄▀]+$", "", linea.rstrip()).rstrip()


def _es_caja(linea: str) -> bool:
    s = _sin_barra(linea).strip()
    return bool(s) and (s[0] in CAJA or s[-1] in CAJA)


def nombre_modelo(fila: str) -> str:
    """Nombre del modelo de una fila del selector: lo de antes del primer « • » o « · », sin fecha final."""
    s = _sin_barra(fila).strip().strip("│").strip()
    if s.startswith("›"):
        s = s[1:].strip()
    s = re.split(r" • | · ", s, maxsplit=1)[0].strip()
    return re.sub(r"\s+\d+/\d+$", "", s)


_MARCA_0X = re.compile(r"may use data for ai training|preview model|free while|free for now|free access|temporary price", re.I)


def precio(linea: str):
    """Horas que gasta una hora del modelo, leído del bloque bajo su fila: «4x» → 4, «Paid plan» → PAGO, la marca de los
    gratis («May use data for AI training», «Preview model…», «Free while…») → 0. SIN línea de precio ni marca → None
    (desconocido): una fila a medio dibujar o recortada NO es 0x (30-10, f530: el 0 por defecto eligió Glyph, que vale 1x,
    y gastó 1 h del saldo). Acepta varias líneas: si el nombre del modelo ocupa 2 líneas («GPT-6.1 Terra … Promotional» /
    «· 1 session a day»), el precio está en la 3.ª y no en la 2.ª (medido 28-10)."""
    lineas = [_sin_barra(l).strip().strip("│").strip() for l in str(linea).splitlines()]
    if any(l.startswith("Paid plan") for l in lineas):
        return PAGO
    for l in lineas:
        m = re.match(r"(\d+(?:\.\d+)?)x\b", l)
        if m:
            v = float(m.group(1))
            return int(v) if v.is_integer() else v
    if any(_MARCA_0X.search(l) for l in lineas):
        return 0
    return None


def precio_de_texto(txt):
    """Inverso de _precio_texto: «4x» → 4, «Paid plan» → PAGO, otra cosa → None."""
    if txt == "Paid plan":
        return PAGO
    m = re.fullmatch(r"(\d+(?:\.\d+)?)x", str(txt or ""))
    if not m:
        return None
    v = float(m.group(1))
    return int(v) if v.is_integer() else v


def incoherencias(catalogo, previos):
    """{modelo: precio anterior} de los que ahora salen a 0x y antes se vieron de pago o ≥ 1x: la lectura no es fiable."""
    return {m: previos[m] for m, p in catalogo.items() if p == 0 and (previos.get(m) or 0) > 0}


def _fila_cruda(pantalla: str):
    """(fila resaltada, bloque de debajo): el bloque son las líneas siguientes hasta cerrar el recuadro del modelo."""
    lineas = pantalla.splitlines()
    for i, l in enumerate(lineas):
        if "│ › " in l:
            bloque = []
            for x in lineas[i + 1:i + 5]:
                if _sin_barra(x).strip()[:1] in ("└", "╰", "┌", "╭"):
                    break
                bloque.append(x)
            return _sin_barra(l).strip(), chr(10).join(bloque)
    return None


def fila_resaltada(pantalla: str):
    """(nombre, precio) de la fila resaltada del selector de modelos, o None si no hay selector."""
    f = _fila_cruda(pantalla)
    if not f:
        return None
    return nombre_modelo(f[0]), precio(f[1])


def horas_restantes(pantalla: str):
    """Horas que quedan según «N/M hours remaining», o None si no se ve."""
    m = re.search(r"(\d+(?:\.\d+)?)(?:/\d+(?:\.\d+)?)? hours? remaining", pantalla)
    if not m:
        return None
    v = float(m.group(1))
    return int(v) if v.is_integer() else v


def en_casa(pantalla: str) -> bool:
    """La entrada está libre (placeholder de tarea nueva)."""
    return "Enter a coding task" in pantalla


def en_selector(pantalla: str) -> bool:
    return "choose model" in pantalla


def sesion_cerrada(pantalla: str) -> bool:
    return "Ending session" in pantalla


def termino(pantalla_antes: str, pantalla_ahora: str) -> bool:
    """La tarea acabó: hay una marca «⎘ • <duración>» nueva, la entrada vuelve a estar libre y no está trabajando."""
    nuevas = len(MARCA_FIN.findall(pantalla_ahora)) > len(MARCA_FIN.findall(pantalla_antes))
    trabajando = re.search(r"^\s*working\.\.\.", pantalla_ahora, re.M) is not None
    return nuevas and en_casa(pantalla_ahora) and not trabajando


def rechazo(pantalla: str):
    """Texto del aviso si freebuff rechazó el mensaje (p. ej. «Not enough hours for …»), o None."""
    lineas = [_sin_barra(l).strip().strip("│").strip() for l in pantalla.splitlines()]
    for i, l in enumerate(lineas):
        if l.startswith("Not enough hours") or (l.startswith("Enter: retry") and "back to draft" in l):
            j = i
            while j > 0 and lineas[j - 1] and not lineas[j - 1].startswith(("┌", "╭", "─")):
                j -= 1
            return " ".join(x for x in lineas[j:i + 2] if x and not x.startswith(("└", "╰", "─"))).strip()
    return None


# T10: «sin cuota» visto en la pantalla de freebuff. 429 / rate limit cuentan siempre; los fallos de red o de proxy solo
# cuando el trabajo va con --proxy (sin él, un fallo de red cualquiera sigue siendo lo que era).
_CUOTA_PANTALLA = re.compile(r"(?<![\w.])429(?![\w.])|too many requests|rate[ -]?limit", re.I)
_RED_PROXY = re.compile(r"proxy|tunnel|ECONNREFUSED|ENOTFOUND|ETIMEDOUT|ECONNRESET|connection refused|fetch failed|"
                        r"network error|unable to connect|socket hang up", re.I)
_SIN_RED = re.compile(r"can.t reach|another network", re.I)  # T28: freebuff sin llegar a sus servidores
AVISO_SIN_RED = "freebuff no llega a sus servidores: revisa la conexión"


def cuota_red(pantalla: str, tarea: str = "", proxy: bool = False):
    """Línea de la pantalla que dice «sin cuota» (429 / límite) o, con proxy, un fallo de red o de proxy; None si no hay.
    Se saltan las líneas que son eco del encargo."""
    for l in pantalla.splitlines():
        l = _sin_barra(l).strip().strip("│").strip()
        if not l or es_eco(l, tarea):
            continue
        if _CUOTA_PANTALLA.search(l) or (proxy and (_RED_PROXY.search(l) or _SIN_RED.search(l))):
            return l[:160]
    return None


def sin_red(pantalla: str, tarea: str = ""):
    """T28: True si la pantalla dice que freebuff no llega a sus servidores (se mira sin proxy: con proxy es cuota)."""
    for l in pantalla.splitlines():
        l = _sin_barra(l).strip().strip("│").strip()
        if l and not es_eco(l, tarea) and _SIN_RED.search(l):
            return True
    return False


class SinRed(Exception):
    """Con --consola freebuff no llega a sus servidores y no hay proxy: es la red, no la cuota."""


# T15: freebuff acaba un turno con un recuadro «Error» («The model did not complete a usable response.») o vuelve al
# cuadro de escribir sin haber hecho nada; sin esto el trabajo esperaba hasta el plazo.
_HORA_MSG = re.compile(r"^\s*\[\d{1,2}:\d{2}\]\s*$")
_SIN_RESPUESTA = "el modelo no dio una respuesta"
AVISO_ERROR_MODELO = "freebuff: el modelo no dio una respuesta útil (2 intentos)"


def error_modelo(pantalla: str, tarea: str = ""):
    """Texto del error de freebuff en el turno ACTUAL (lo de después de la última hora «[hh:mm]» del eco del encargo), o
    None. Cuenta: un recuadro «Error» (con cualquier texto), una línea «The model did not complete a usable response»
    dentro de un recuadro, o el cuadro de escribir ocioso sin trabajo del modelo (devuelve «el modelo no dio una
    respuesta…»). No cuenta el eco del encargo ni los anuncios (solo se miran recuadros que se titulan «Error»)."""
    lineas = pantalla.splitlines()
    ini = max((i for i, l in enumerate(lineas) if _HORA_MSG.match(l)), default=-1)
    turno = lineas[ini + 1:]
    for i, l in enumerate(turno):
        t = _sin_barra(l).strip().strip("│").strip()
        if not t or es_eco(t, tarea):
            continue
        en_caja = _sin_barra(l).strip().startswith("│")
        previa = next((_sin_barra(x).strip() for x in reversed(turno[:i]) if x.strip()), "")
        if re.fullmatch(r"Error:?", t, re.I) and en_caja and previa[:1] in ("╭", "┌"):
            cuerpo = []
            for x in turno[i + 1:]:
                x = _sin_barra(x).strip()
                if not x or x[0] in "╰└":
                    break
                cuerpo.append(x.strip("│").strip())
            return " ".join(["Error"] + [c for c in cuerpo if c])[:200]
        if en_caja and t.lower().startswith("the model did not complete a usable response"):
            return "Error " + t[:160]
    if ini >= 0:
        texto = "\n".join(turno)
        if en_casa(texto) and not re.search(r"^\s*working\.\.\.", texto, re.M) and not MARCA_FIN.search(texto) \
                and not lineas_trabajo(texto, tarea=tarea):
            return _SIN_RESPUESTA + " (la entrada quedó libre sin trabajo)"
    return None


# 23-11: freebuff no envía un mensaje repetido («breaks the usage policy… counts as strike N today»): no se reintenta.
_POLITICA = re.compile(r"breaks the usage policy|counts as strike", re.I)
_STRIKE_N = re.compile(r"strike\s+(\d+)", re.I)


def bloqueo_politica(pantalla: str, tarea: str = ""):
    """None si no hay aviso de política de uso en el turno actual; si lo hay, el N de «strike N» (0 si no se lee). Solo
    cuenta texto DENTRO de una caja (el modelo puede citar la frase) y que no sea el eco del encargo; el aviso viene
    partido en varias líneas con bordes, así que se une antes de buscar."""
    lineas = pantalla.splitlines()
    ini = max((i for i, l in enumerate(lineas) if _HORA_MSG.match(l)), default=-1)
    trozos = []
    for l in lineas[ini + 1:]:
        s = _sin_barra(l).strip()
        if not s.startswith("│"):
            continue
        t = s.strip("│").strip()
        if t and not es_eco(t, tarea):
            trozos.append(t)
    plano = " ".join(" ".join(trozos).split())
    if not _POLITICA.search(plano):
        return None
    m = _STRIKE_N.search(plano)
    return int(m.group(1)) if m else 0


def aviso_politica(strike) -> str:
    return ("freebuff bloqueó el mensaje por su política de uso" + (f" (strike {strike} de hoy)" if strike else "")
            + ": no se reintenta ni se cambia de modelo")


# T16: el modelo gratis saturado o devuelto («is at capacity», «busy or unavailable», «purchase was refunded… Start a new
# session», «pick another model») no es «respuesta no útil»: es modelo no disponible (solo --consola).
_NO_DISPONIBLE = re.compile(r"at capacity|busy or unavailable|purchase was refunded|pick another model", re.I)


def no_disponible(err) -> bool:
    """El texto de error_modelo dice que el modelo está saturado, devuelto o no disponible."""
    return bool(err) and _NO_DISPONIBLE.search(err) is not None


_UNIDAD_S = {"ms": 0.001, "millisecond": 0.001, "milliseconds": 0.001, "s": 1, "sec": 1, "secs": 1, "second": 1,
             "seconds": 1, "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60, "h": 3600, "hour": 3600,
             "hours": 3600}
_ESPERA_NUM = re.compile(r"(?:retry|try again|wait|resets?|available|after)\b[^0-9\n]{0,40}?(\d+(?:[.,]\d+)?)\s*"
                         r"(ms|milliseconds?|secs?|seconds?|mins?|minutes?|hours?|s|m|h)\b", re.I)


def espera_pedida(texto, defecto=None, tope=None):
    """Segundos que pide esperar el aviso de cuota («retry in 44s», «try again in 2 minutes»); sin número, `defecto`
    (20 s); nunca más de `tope` (120 s) ni menos de 1."""
    defecto = ESPERA_DEFECTO_S if defecto is None else defecto
    tope = ESPERA_TOPE_S if tope is None else tope
    m = _ESPERA_NUM.search(str(texto or ""))
    seg = defecto
    if m:
        seg = float(m.group(1).replace(",", ".")) * _UNIDAD_S[m.group(2).lower()]
    seg = max(min(seg, tope), min(1, tope))
    return int(seg) if float(seg).is_integer() else round(seg, 1)


_RETIRADO = re.compile(r"retired|no longer available|discontinued|deprecat|end of life|(?<![\w.])410(?![\w.])|"
                       r"(?<!\w)gone(?!\w)", re.I)


def retirado(texto) -> bool:
    """El aviso dice que el modelo está retirado (410, «no longer available»…): no se espera, se descarta."""
    return bool(texto) and _RETIRADO.search(str(texto)) is not None


_CLAUDE = re.compile(r"claude|sonnet|opus|haiku|anthropic", re.I)
_CAE_A_CLAUDE = re.compile(r"(fall(?:s|ing)?\s*back|fell\s*back|switch(?:es|ed|ing)?|rout(?:e|es|ed|ing)|using|"
                           r"retry(?:ing)?\s+with|takes?\s+\d+\s+hours?)\b[^\n]{0,70}\b(claude|sonnet|opus|haiku)\b", re.I)


def cae_a_claude(pantalla: str, tarea: str = ""):
    """Línea de la pantalla que dice que freebuff pasa a un modelo de Anthropic (con un 429 en modo free cae a Sonnet,
    medido 22-10), o None. Se saltan el eco del encargo; el texto del asistente solo cuenta si habla de «pasar a»."""
    for l in pantalla.splitlines():
        l = _sin_barra(l).strip().strip("│").strip()
        if l and not es_eco(l, tarea) and _CAE_A_CLAUDE.search(l):
            return l[:160]
    return None


_COLA_PUESTO = re.compile(r"#(\d+)(?:\s+in the queue)?\s*\(about\s*(\d+)\s*s\)", re.I)


def estado_cola(texto: str):
    """(puesto, segundos) si freebuff dice que el modelo está en cola AHORA («busy — you're #37 in the queue (about 28s)…
    Still in the queue: #26 (about 17s)…») y aún no ha dicho «is answering now»; None si no. Medido 28-10: Nemotron
    3.5 Lightning hace cola en cada llamada del agente (un encargo corto tardó 162 s, ~85 s de ellos en cola)."""
    plano = " ".join(str(texto).split())
    q = plano.lower().rfind("in the queue")
    if q < 0 or plano.lower().rfind("answering now") > q:
        return None
    ultimo = None
    for m in _COLA_PUESTO.finditer(plano[max(0, q - 60):]):
        ultimo = (int(m.group(1)), int(m.group(2)))
    return ultimo


def duracion_larga(segundos) -> str:
    """Formato único del tiempo: «16 s» bajo 1 min, «1 min 42 s» hasta 1 h, «1 h 2 min» desde 1 h."""
    s = int(round(segundos))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60} s"
    return f"{s // 3600} h {(s % 3600) // 60} min"


class Latido:
    """Mientras dura un trozo lento (abrir freebuff, leer el selector…) escribe cada `cada` s una línea viva en progreso.log:
    «abriendo freebuff · 20 s». Sirve a la pestaña para no quedarse callada."""

    def __init__(self, srv, texto, cada=10):
        self.srv, self.texto, self.cada = srv, texto, cada

    def __enter__(self):
        self.t0 = time.time()
        self.ev = threading.Event()

        def vivo():
            while not self.ev.wait(self.cada):
                try:
                    self.srv.progreso([f"{self.texto} · {int(time.time() - self.t0)} s"])
                except OSError:
                    pass
        threading.Thread(target=vivo, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.ev.set()
        fases = self.srv.__dict__.setdefault("fases", {})
        fases[self.texto] = round(time.time() - self.t0, 1)  # para medir dónde se va el tiempo
        try:
            self.srv.guardar(arranque_s=dict(fases))
        except (OSError, AttributeError):
            pass


def dur_espera(segundos) -> str:
    """Una espera: «0.2 s» / «44 s» bajo 1 min (sin redondear lo pequeño), el formato único desde 1 min."""
    return f"{segundos:g} s" if segundos < 60 else duracion_larga(segundos)


def _bloques(bs):
    """Aplana los bloques de un mensaje de freebuff (pueden anidar en «blocks» o «children»)."""
    for b in bs or []:
        if isinstance(b, dict):
            yield b
            yield from _bloques(b.get("blocks") or b.get("children"))


def _campo(m, clave):
    """Campo de un mensaje de freebuff: va en el propio mensaje (medido 29-10) o, en versiones viejas, en su metadata."""
    v = m.get(clave)
    return v if v not in (None, "") else (m.get("metadata") or {}).get(clave)


def chat_completo(mensajes) -> bool:
    """El último mensaje del asistente ya está terminado (isComplete)."""
    ais = [m for m in mensajes or [] if isinstance(m, dict) and m.get("variant") == "ai" and m.get("blocks")
           and any(b.get("type") != "mode-divider" for b in _bloques(m["blocks"]))]
    return bool(ais) and _campo(ais[-1], "isComplete") in (True, "True", "true")


def _bloques_de_este_mensaje(mensajes, tarea):
    """Bloques del asistente DESPUÉS del último mensaje de usuario que es este encargo (incluye los «continúa»)."""
    ms = [m for m in mensajes or [] if isinstance(m, dict)]
    clave = _plano(str(tarea))[:60]
    ini = None
    for i, m in enumerate(ms):
        if m.get("variant") == "user" and clave and _plano(str(m.get("content", ""))).startswith(clave):
            ini = i  # el último que sea el encargo
    if ini is None:
        ini = next((i for i in range(len(ms) - 1, -1, -1) if ms[i].get("variant") == "user"
                    and not str(ms[i].get("content", "")).startswith(MENSAJE_CONTINUAR[:30])), -1)
    return [b for m in ms[ini + 1:] if m.get("variant") == "ai" for b in _bloques(m.get("blocks"))]


def respuesta_de_chat(mensajes, tarea):
    """Texto de la respuesta del asistente a ESTE encargo, sacado de chat-messages.json de freebuff (no de la pantalla):
    los bloques «text» que no son pensamiento («reasoning») tras la última herramienta; sin herramientas, todos.
    Sin pensamiento, sin rótulos de herramientas, con tablas y enlaces tal cual. None si no hay respuesta."""
    bloques = _bloques_de_este_mensaje(mensajes, tarea)
    ult = max((i for i, b in enumerate(bloques) if b.get("type") == "tool"), default=-1)

    def textos(bs):
        return [str(b.get("content", "")) for b in bs if b.get("type") == "text" and b.get("textType") != "reasoning"
                and str(b.get("content", "")).strip()]
    t = textos(bloques[ult + 1:]) or textos(bloques)
    return "".join(t).strip() or None


def comandos_terminal(mensajes, tarea):
    """Comandos de las llamadas a run_terminal_command de las respuestas a ESTE encargo, en orden."""
    res = []
    for b in _bloques_de_este_mensaje(mensajes, tarea):
        if b.get("type") == "tool" and b.get("toolName") == "run_terminal_command":
            entrada = b.get("input")
            if isinstance(entrada, str):
                try:
                    entrada = json.loads(entrada)
                except ValueError:
                    entrada = {"command": entrada}
            c = (entrada or {}).get("command") if isinstance(entrada, dict) else None
            if c:
                res.append(str(c))
    return res


def comando_corto(cmd, n=60):
    c = " ".join(str(cmd).split())
    return c if len(c) <= n else c[:n - 1] + "…"


_REDIRECCION = re.compile(r"(?<![<\w&])\d?>>?\s*(\"[^\"]+\"|'[^']+'|[^\s;|&<>]+)")
_VERBOS_ESCRIBEN = re.compile(r"(?<![\w-])(tee|cp|mv|mkdir|touch|rm|rmdir|del|New-Item|Set-Content|Add-Content|Out-File|"
                              r"Copy-Item|Move-Item|Remove-Item|Rename-Item)(?![\w-])", re.I)
_FRAGMENTO = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s;|&<>]+")
_MIRA_ESCRIBIR = re.compile(r"open\(|\.write|write_text|sed\s+-i|shutil|os\.(remove|rename|makedirs)|Invoke-WebRequest|curl\s|wget\s", re.I)


def _destino(r, raiz):
    """Path absoluto de un token de ruta de un comando (o None si no es una ruta que se pueda resolver)."""
    r = r.strip().strip("\"'")
    if not r or r.startswith(("-", "$", "%", "~", "&")) or r.lower() in ("/dev/null", "nul", "$null"):
        return None
    m = re.match(r"^/([a-zA-Z])(?:/(.*))?$", r)
    if m:
        return Path(f"{m.group(1).upper()}:/{m.group(2) or ''}")
    if re.match(r"^[A-Za-z]:[\\/]?", r):
        return Path(r)
    if r.startswith("/"):
        return None
    if re.search(r"[*?<>|]", r):
        return None
    return raiz / r


def _fuera(destino, raiz):
    try:
        destino.resolve().relative_to(raiz)
        return False
    except ValueError:
        return True
    except OSError:
        return False


def escrituras_terminal(mensajes, tarea, cwd):
    """(seguras, dudosas) de lo que los run_terminal_command de ESTE encargo escribieron fuera de `cwd`. seguras = rutas que son
    destino de una redirección (>, >>), tee, cp, mv, mkdir, touch, rm, New-Item, Set-Content, Out-File, Copy-Item…;
    dudosas = comandos (cortos) con una ruta fuera que escriben por otro camino (python open(…,'w'), sed -i…). De mejor esfuerzo:
    un comando que escriba por un camino que no se reconoce no se detecta."""
    raiz = Path(cwd).resolve()
    seguras, dudosas = [], []
    for cmd in comandos_terminal(mensajes, tarea):
        destinos = [m.group(1) for m in _REDIRECCION.finditer(cmd)]
        for seg in re.split(r"&&|\|\||;|\|", cmd):
            fr = _FRAGMENTO.findall(seg)
            for i, t in enumerate(fr):
                if _VERBOS_ESCRIBEN.fullmatch(t.strip("\"'")):
                    destinos += [x for x in fr[i + 1:] if not x.startswith("-") and not _VERBOS_ESCRIBEN.fullmatch(x)]
                    break
        encontradas = []
        for d in destinos:
            dest = _destino(d, raiz)
            if dest is not None and _fuera(dest, raiz):
                ruta = str(dest.resolve()) if ".." in d else str(dest).replace("/", chr(92))
                if ruta.rstrip(chr(92)) != ruta and len(ruta) > 3:
                    ruta = ruta.rstrip(chr(92))
                if ruta not in seguras:
                    seguras.append(ruta)
                encontradas.append(ruta)
        if not encontradas and _MIRA_ESCRIBIR.search(cmd):
            fuera_en_cmd = [t for t in _FRAGMENTO.findall(cmd) for u in re.findall(r"(?:[A-Za-z]:[\\/][^\s'\")]*|/[a-zA-Z]/[^\s'\")]*|\.\./[^\s'\")]*)", t)
                            if (lambda x: x is not None and _fuera(x, raiz))(_destino(u, raiz))]
            if fuera_en_cmd and comando_corto(cmd) not in dudosas:
                dudosas.append(comando_corto(cmd))
    return seguras, dudosas


def momento_respuesta(mensajes, tarea):
    """(inicio, fin) en epoch s de la respuesta del asistente a ESTE encargo: el id «ai-<ms>-…» del último mensaje del
    asistente da cuándo empezó y metadata.completionTime («8s», «1m 2s») cuánto tardó. None si no se puede leer.
    Sirve para saber cuándo acabó cada trabajo aunque el chat siga creciendo con los siguientes."""
    ms = [m for m in mensajes or [] if isinstance(m, dict)]
    clave = _plano(str(tarea))[:60]
    ini = max((i for i, m in enumerate(ms) if m.get("variant") == "user" and clave
               and _plano(str(m.get("content", ""))).startswith(clave)), default=-1)
    ais = [m for m in ms[ini + 1:] if m.get("variant") == "ai" and re.match(r"ai-\d{10,}", str(m.get("id", "")))]
    if not ais:
        return None
    ultimo = ais[-1]
    inicio = int(re.match(r"ai-(\d+)", ultimo["id"]).group(1)) / 1000
    dur = 0.0
    for n, u in re.findall(r"(\d+(?:\.\d+)?)\s*(h|m|s)", str(_campo(ultimo, "completionTime") or "")):
        dur += float(n) * {"h": 3600, "m": 60, "s": 1}[u]
    return round(inicio, 1), round(inicio + dur, 1)


_HERRAMIENTA_ESCRIBE = re.compile(r"write|replace|edit|create|delete|apply|patch|rename|move", re.I)


def escrituras_fuera(mensajes, tarea, cwd):
    """Rutas que las herramientas de ESCRIBIR de freebuff (write_file, str_replace…) tocaron fuera de `cwd` en este encargo.
    freebuff 0.2.34 no tiene modo para limitarse a la carpeta (medido: ni opción ni ajuste; su write_file escribió fuera
    de la copia sin pedir permiso), así que se detecta y se avisa; no se borra nada."""
    raiz = Path(cwd).resolve()
    fuera = []
    for b in _bloques_de_este_mensaje(mensajes, tarea):
        if b.get("type") != "tool" or not _HERRAMIENTA_ESCRIBE.search(str(b.get("toolName", ""))):
            continue
        entrada = b.get("input")
        if isinstance(entrada, str):
            try:
                entrada = json.loads(entrada)
            except ValueError:
                entrada = {}
        if not isinstance(entrada, dict):
            continue
        ruta = entrada.get("path") or entrada.get("file_path")
        if not ruta:
            continue
        try:
            destino = Path(ruta) if os.path.isabs(str(ruta)) else raiz / str(ruta)
            destino.resolve().relative_to(raiz)
        except ValueError:
            if str(ruta) not in fuera:
                fuera.append(str(ruta))
        except OSError:
            pass
    return fuera


def localizar_chat(cwd, tarea, desde=0.0):
    """(id, mensajes) del chat de freebuff que contiene ESTE encargo, o (None, None). Al continuar una conversación
    (--continue) freebuff abre una carpeta de sesión nueva (casi vacía) pero escribe en la del chat continuado: por eso no
    vale «la carpeta nueva», se busca por el texto del usuario entre los chats tocados desde `desde` (epoch), el más
    reciente primero."""
    clave = _plano(str(tarea))[:60]
    d = dir_chats(cwd)
    if not d.is_dir() or not clave:
        return None, None
    cand = []
    for c in d.iterdir():
        p = c / "chat-messages.json"
        try:
            cand.append((p.stat().st_mtime, c.name, p))
        except OSError:
            continue
    for mt, nombre, p in sorted(cand, reverse=True)[:20]:
        if mt < desde - 5:
            break
        try:
            ms = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if any(isinstance(m, dict) and m.get("variant") == "user" and _plano(str(m.get("content", ""))).startswith(clave) for m in ms):
            return nombre, ms
    return None, None


def sin_razonamiento(lineas):
    """Líneas de trabajo sin los bloques «Thinking» (rótulo «• Thinking» / «▸ Thinking» y su texto sangrado, en inglés):
    solo quedan los pasos y el texto de respuesta."""
    res, sangria = [], None
    for l in lineas:
        if not l.strip():
            continue
        ind = len(l) - len(l.lstrip())
        if re.match(r"[•▸▾►]?\s*Thinking\b", l.strip()):
            sangria = ind
            continue
        if sangria is not None and ind > sangria:
            continue
        sangria = None
        res.append(l)
    return res


def respuesta_de_lineas(lineas) -> str:
    """Respuesta final a partir de las líneas de trabajo ya emitidas (no se pierden aunque la pantalla se haya
    desplazado): lo de después del último bloque «• …», como respuesta_final."""
    trabajo = [l for l in lineas if l.strip()]
    cab = [i for i, l in enumerate(trabajo) if l.strip().startswith("• ")]
    if cab:
        base = len(trabajo[cab[-1]]) - len(trabajo[cab[-1]].lstrip())
        i = cab[-1] + 1
        while i < len(trabajo) and len(trabajo[i]) - len(trabajo[i].lstrip()) > base:
            i += 1
        resto = trabajo[i:] or trabajo
    else:
        base, resto = 0, trabajo
    return "\n".join(l[base:] if l[:base].strip() == "" else l.strip() for l in resto).strip("\n")


# T17: al cambiar de modelo con una sesión de otro abierta, freebuff pide confirmar: «<modelo> takes N hours from your
# balance. This ends your current model session… Enter: confirm and send  Esc: back to draft».
_DIALOGO_CAMBIO = re.compile(r"(?P<modelo>[^│╭╮╰╯─]*?\S)\s+takes\s+(?P<horas>\d+)\s+hours?\s+from\s+your\s+balance", re.I)


def dialogo_cambio_sesion(pantalla: str):
    """(modelo, horas) si en pantalla está el diálogo de confirmar el cambio de sesión de modelo; None si no."""
    plano = " ".join(_sin_barra(l).strip().strip("│").strip() for l in pantalla.splitlines())
    if not re.search(r"Enter:\s*confirm and send", plano, re.I):
        return None
    m = None
    for m in _DIALOGO_CAMBIO.finditer(plano):
        pass
    if not m:
        return None
    return m.group("modelo").strip().split("  ")[-1].strip(), int(m.group("horas"))


def lineas_nuevas_desde(base: str, actual: str):
    """Líneas de `actual` que no estaban en `base` (cuenta repeticiones): el texto salido DESPUÉS de elegir el modelo o
    de mandar la tarea, sin lo que quedó en pantalla de antes (p. ej. el «rate-limited» de otro modelo)."""
    from collections import Counter
    resto = Counter(l.strip() for l in base.splitlines())
    nuevas = []
    for l in actual.splitlines():
        k = l.strip()
        if resto.get(k, 0) > 0:
            resto[k] -= 1
        else:
            nuevas.append(l)
    return nuevas


def _plano(s: str) -> str:
    return " ".join(s.split())


def es_eco(linea: str, tarea: str) -> bool:
    """La línea es un trozo (de al menos 20 caracteres) del encargo enviado, que freebuff repite envuelto."""
    t = _plano(linea)
    return bool(tarea) and len(t) >= 20 and t in _plano(tarea)


def _filtrar(lineas, vacias=False, tarea=None):
    """[(índice, línea)] de trabajo: sin recuadros (anuncios, encuesta, entrada, avisos), logo, pie, barras ni el
    eco del encargo."""
    cajas = [i for i, l in enumerate(lineas) if _es_caja(l)]
    tope = cajas[-1] if cajas else len(lineas)  # todo lo de debajo del último recuadro (la entrada) es el pie
    fuera = []
    for i, l in enumerate(lineas[:tope]):
        s = _sin_barra(l)
        t = s.strip()
        if not t:  # vacía o solo la barra de desplazamiento
            if vacias:
                fuera.append((i, ""))
            continue
        if set(l.strip()) <= LOGO:
            continue  # logo
        if _es_caja(l) or any(a in t for a in ADORNOS) or any(r.search(t) for r in RUIDO) or es_eco(t, tarea):
            continue
        fuera.append((i, s))
    return fuera


def lineas_trabajo(pantalla: str, vacias: bool = False, tarea: str = None):
    """Líneas de trabajo de la pantalla (acciones «• Create x», texto del asistente), sin anuncios ni adornos.
    Con `tarea`, también sin los trozos del encargo que freebuff repite."""
    return [l for _, l in _filtrar(pantalla.splitlines(), vacias, tarea)]


_ACCION_ESCRIBE = re.compile(r"^\s*•\s+(?:Create|Edit|Write|Update|Replace|Delete)\s+(\S.*?)\s*$")


def archivos_escritos(lineas, cwd=None):
    """Rutas que freebuff dice haber creado o editado en sus líneas «• Create x» / «• Edit x» (relativas a cwd si cabe)."""
    res = []
    for l in lineas:
        m = _ACCION_ESCRIBE.match(l)
        if not m:
            continue
        ruta = m.group(1)
        if cwd and os.path.isabs(ruta):
            try:
                ruta = str(Path(ruta).resolve().relative_to(Path(cwd).resolve()))
            except (ValueError, OSError):
                pass
        ruta = ruta.replace("\\", "/")
        if ruta not in res:
            res.append(ruta)
    return res


def nuevas_lineas(emitidas, actuales):
    """Lo de `actuales` que no estaba en `emitidas`, aunque la pantalla se haya desplazado."""
    for k in range(min(len(emitidas), len(actuales)), 0, -1):
        if emitidas[-k:] == actuales[:k]:
            return actuales[k:]
    vistos = set(emitidas)
    return [l for l in actuales if l not in vistos]


def respuesta_final(pantalla: str) -> str:
    """Texto de la respuesta final: lo de después del último bloque «• …» (pensamiento, acción) hasta la marca."""
    lineas = pantalla.splitlines()
    marcas = [i for i, l in enumerate(lineas) if MARCA_FIN.search(l)]
    corte = marcas[-1] if marcas else len(lineas)
    trabajo = [l for i, l in _filtrar(lineas, vacias=True) if i < corte]
    cab = [i for i, l in enumerate(trabajo) if l.strip().startswith("• ")]
    if cab:
        base = len(trabajo[cab[-1]]) - len(trabajo[cab[-1]].lstrip())
        i = cab[-1] + 1
        while i < len(trabajo) and (not trabajo[i].strip() or len(trabajo[i]) - len(trabajo[i].lstrip()) > base):
            i += 1
        resto = trabajo[i:] or trabajo
    else:
        base, resto = 0, trabajo
    resto = [l[base:] if l[:base].strip() == "" else l.strip() for l in resto]
    return "\n".join(resto).strip("\n")


def elegir_modelo(catalogo, horas, descartados):
    """Primer modelo de la ESCALERA que sale en el catálogo, no es de pago, cabe en las horas y no está descartado."""
    for m in ESCALERA:
        if m in descartados or m not in catalogo:
            continue
        p = catalogo[m]
        if p == PAGO or (horas is not None and p > horas):
            continue
        return m
    return None


def limpiar_motivo(texto, n=80) -> str:
    """Un motivo de fallo en UNA frase limpia: sin los restos de la pantalla de freebuff («Enter: retry», «Esc: …», «Es…» cortado,
    cajas), la primera frase y como mucho `n` caracteres."""
    t = " ".join(str(texto or "").replace("│", " ").replace("┃", " ").split())
    t = re.sub(r"\b(Enter|Esc|Tab)\s*:.*$", "", t)           # «Enter: retry …», «Esc: back to draft»
    t = re.sub(r"\s+(Es|Ent|En|E)\b[\w…]*[;:.…]*\s*$", "", t)  # restos cortados («Es», «Ent…»)
    t = re.sub(r"\bThe operation timed out\b\.?", "se agotó el tiempo de espera", t, flags=re.I)
    t = re.split(r"(?<=[.!?])\s+", t.strip(" ;,.-"), maxsplit=1)[0] if t.strip() else t
    t = t.strip(" ;,.-")
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


class Frenado(Exception):
    """Una guarda de --consola frenó el envío (precio dudoso, horas sin leer, pie que no confirma el modelo): nada se manda."""


class PrecioDudoso(Frenado):
    """El precio 0x del modelo no está confirmado: no se le manda la tarea."""

    def __init__(self, modelo, motivo):
        self.modelo, self.motivo = modelo, motivo
        super().__init__(f"precio dudoso: no mando la tarea con {modelo} ({motivo})")


def _resumen_incoherencias(malos):
    return ", ".join(f"{m} sale 0x y antes {_precio_texto(p) if p is not None else '?'}" for m, p in malos.items())


def modelo_en_pie(pantalla: str):
    """Modelo que freebuff enseña en su pie (la línea de debajo del recuadro de entrada: «Glyph Cluster · ~/carpeta · /model
    to change»), o None si no se lee. El pie no enseña el multiplicador (medido 30-10): solo el nombre."""
    lineas = pantalla.splitlines()
    for i in range(len(lineas) - 1, -1, -1):
        if _sin_barra(lineas[i]).strip()[:1] in ("╰", "└"):
            for x in lineas[i + 1:i + 3]:
                if x.strip():
                    nombre = nombre_modelo(x)
                    return nombre or None
            return None
    return None


class SinModelo(Exception):
    """Con --consola no queda ningún modelo gratis (a 0 h) disponible. `motivos` = {modelo: motivo}."""

    def __init__(self, motivos):
        self.motivos = dict(motivos)
        self.motivos = {m: limpiar_motivo(x) or "no disponible" for m, x in self.motivos.items()}
        super().__init__("; ".join(f"{m}: {x}" for m, x in self.motivos.items()) or "ninguno disponible")

    def resumen(self, tope=240):
        """El mismo texto en UNA línea de ≤ `tope` caracteres: si los motivos son largos, cada uno se corta en su «(»."""
        completo = " ".join(str(self).split())
        if len(completo) <= tope:
            return completo
        corto = "; ".join(f"{m}: {' '.join(str(x).split()).split(' (')[0][:40]}" for m, x in self.motivos.items())
        return corto if len(corto) <= tope else corto[:tope - 1] + "…"


def ruta_rapidez() -> Path:
    return Path(os.environ.get("FB_RAPIDEZ") or Path.home() / ".freebuff" / "rapidez.json")


def leer_rapidez() -> dict:
    """{modelo: {"seg": lo que tardó la última vez que respondió, "fallo_hasta": epoch hasta el que está enfriado}}."""
    try:
        d = json.loads(ruta_rapidez().read_text(encoding="utf-8")).get("modelos", {})
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def apuntar_rapidez(modelo, seg=None, enfriar_s=None) -> None:
    """Apunta cuánto tardó `modelo` (seg) o lo enfría `enfriar_s` segundos. Nunca desde una simulación (el que llama lo evita)."""
    d = leer_rapidez()
    e = d.setdefault(modelo, {})
    if seg is not None:
        e["seg"] = round(float(seg), 1)
        e["medido"] = int(time.time())
        e.pop("fallo_hasta", None)
    if enfriar_s:
        e["fallo_hasta"] = int(time.time() + enfriar_s)
    try:
        ruta = ruta_rapidez()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"modelos": d}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass  # sin rapidez apuntada el orden es el de siempre


def modelos_en_orden(ahora=None):
    """MODELOS_0H en orden vivo: primero los no enfriados, por potencia (el orden de MODELOS_0H), y al final los enfriados
    (cola larga, saturación o cuota en los últimos 15 min), también por potencia. La rapidez medida se apunta pero ya no ordena."""
    ahora = time.time() if ahora is None else ahora
    r = leer_rapidez()

    def clave(m):
        e = r.get(m) or {}
        frio = float(e.get("fallo_hasta") or 0) > ahora
        return (1 if frio else 0, MODELOS_0H.index(m))
    return sorted(MODELOS_0H, key=clave)


def elegir_modelo_consola(catalogo, descartados, pedido="auto"):
    """(modelo, motivos). El modelo fijado por el usuario primero (si no es de pago); el respaldo, solo de MODELOS_0H y solo si
    no cuesta horas, en el orden vivo (modelos_en_orden). motivos = por qué no vale cada candidato descartado."""
    candidatos = ([pedido] if pedido and pedido != "auto" else []) + [m for m in modelos_en_orden() if m != pedido]
    motivos = {}
    for m in candidatos:
        if m in descartados:
            motivos[m] = descartados[m]
        elif m not in catalogo:
            motivos[m] = "no sale en el selector"
        elif catalogo[m] == PAGO:
            motivos[m] = "Paid plan"
        elif m in MODELOS_0H and catalogo[m] != 0:
            motivos[m] = f"cuesta {_precio_texto(catalogo[m])}"
        else:
            return m, motivos
    return None, motivos


def argv_freebuff(exe, cwd, continuar=None):
    """Argumentos con los que se abre freebuff; `continuar` = id de conversación (--continue)."""
    argv = [str(exe), "--cwd", str(cwd)]
    if continuar:
        argv += ["--continue", str(continuar)]
    return argv


def dir_chats(cwd) -> Path:
    """Donde freebuff guarda las conversaciones de esa carpeta: <manicode>/<último tramo del cwd>/chats.
    OJO: dos proyectos con el mismo nombre comparten esta carpeta; descubrir_sesion filtra por cwd."""
    base = Path(os.environ.get("FB_CHATS") or Path.home() / ".config" / "manicode" / "projects")
    return base / Path(cwd).resolve().name / "chats"


def cwd_de_chat(cwd, chat_id):
    """Carpeta de trabajo que freebuff guardó en run-state.json de ese chat; None si no la guarda (aún o nunca)."""
    try:
        txt = (dir_chats(cwd) / str(chat_id) / "run-state.json").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")', txt)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def _mismo_cwd(a, b) -> bool:
    try:
        return _comun().normalizar(a) == _comun().normalizar(b)
    except OSError:
        return str(a) == str(b)


def listar_chats(cwd) -> dict:
    """{id de conversación: última modificación (ns) de lo que lleva dentro}."""
    d = dir_chats(cwd)
    res = {}
    if not d.is_dir():
        return res
    for c in d.iterdir():
        if not c.is_dir():
            continue
        try:
            res[c.name] = max([c.stat().st_mtime_ns] + [f.stat().st_mtime_ns for f in c.iterdir()])
        except OSError:
            continue
    return res


def descubrir_sesion(antes, despues, continuado=None, cwd=None):
    """Id de la conversación de este trabajo: la carpeta nueva (la más reciente), si no la tocada, si no la continuada.
    Con `cwd`, se descartan los chats que guardan OTRA carpeta de trabajo (mismo nombre de carpeta, otro proyecto)."""
    def propio(k):
        if not cwd:
            return True
        otro = cwd_de_chat(cwd, k)
        return otro is None or _mismo_cwd(otro, cwd)

    nuevas = sorted(k for k in set(despues) - set(antes) if propio(k))
    if nuevas:
        return nuevas[-1]
    tocadas = sorted(k for k in despues if k in antes and despues[k] != antes[k] and propio(k))
    if tocadas:
        return tocadas[-1]
    return continuado


def _comun():
    ruta = str(Path(__file__).resolve().parent.parent / "consola")
    if ruta not in sys.path:
        sys.path.insert(0, ruta)
    import comun
    return comun


def _con_nota(texto, cwd):
    """consola/nota_cli.py: añade la nota de herramientas cli-anything ya instaladas. Si el módulo no carga, sin nota."""
    try:
        ruta = str(Path(__file__).resolve().parent.parent / "consola")
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
        import nota_cli
        return nota_cli.con_nota(texto, str(cwd))
    except Exception:  # noqa: BLE001
        return texto


def tarea_en_una_linea(texto: str = None, archivo: str = None, cwd=None) -> str:
    """La entrada de freebuff envía con Enter: la tarea va en una sola línea. Con `cwd` (un trabajo NUEVO) se añade la nota
    de CLI (nota_cli.con_nota) si el encargo menciona una herramienta instalada; con --archivo la nota va tras el puntero
    (el archivo original no se toca)."""
    if archivo:
        base = (f"Lee el archivo {archivo} y haz exactamente lo que pide. Al terminar, resume en 3 líneas qué "
                f"archivos cambiaste y cómo lo comprobaste.")
        if cwd is not None:
            try:
                fuente = Path(archivo).read_text(encoding="utf-8", errors="replace")
                con = _con_nota(fuente, cwd)
                if con.startswith(fuente) and len(con) > len(fuente):
                    base = base + " " + con[len(fuente):]
            except Exception:  # noqa: BLE001
                pass
        return re.sub(r"\s*[\r\n]+\s*", " ", base).strip()
    if cwd is not None:
        texto = _con_nota(texto or "", cwd)
    return re.sub(r"\s*[\r\n]+\s*", " ", texto or "").strip()


def _tarea_nueva(a, cwd):
    """Texto de un trabajo nuevo (lanzar/hacer), con la nota de CLI. Con --continuar no hay nota."""
    nota_cwd = None if getattr(a, "continuar", None) else cwd
    if a.archivo:
        return tarea_en_una_linea(archivo=str(Path(a.archivo).resolve()), cwd=nota_cwd)
    return tarea_en_una_linea(texto=a.texto, cwd=nota_cwd)


def _encontrar_raiz_git(cwd: Path):
    cwd = cwd.resolve()
    actual = cwd
    while True:
        if (actual / ".git").exists():
            return actual
        padre = actual.parent
        if padre == actual:
            return None
        actual = padre


def _asegurar_exclude_free(cwd: Path, archivo: str = None):
    if not archivo:
        return
    try:
        cwd_res = cwd.resolve()
        ruta_archivo = Path(archivo).resolve()
        free_dir = (cwd_res / ".free").resolve()
        try:
            ruta_archivo.relative_to(free_dir)
        except ValueError:
            return
        raiz = _encontrar_raiz_git(cwd_res)
        if not raiz:
            return
        info_dir = raiz / ".git" / "info"
        info_dir.mkdir(parents=True, exist_ok=True)
        exclude = info_dir / "exclude"
        contenido = ""
        if exclude.exists():
            contenido = exclude.read_text(encoding="utf-8")
        lineas = contenido.splitlines()
        if ".free/" in lineas or ".free" in lineas:
            return
        if contenido and not contenido.endswith("\n"):
            contenido += "\n"
        contenido += ".free/\n"
        exclude.write_text(contenido, encoding="utf-8")
    except Exception:
        return


# --- procesos

def pid_vivo(pid) -> bool:
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(int(pid), 0)
            return True
        except OSError:
            return False
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        codigo = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(codigo))) and codigo.value == 259  # STILL_ACTIVE
    finally:
        k.CloseHandle(h)


def _abrir(pid):
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    return k, k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION


def creacion_proceso(pid):
    """Hora de creación (epoch) del proceso, o None si no se puede leer."""
    if not pid or os.name != "nt":
        return None
    from ctypes import wintypes
    k, h = _abrir(pid)
    if not h:
        return None
    try:
        ft = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(wintypes.HANDLE(h), *[ctypes.byref(f) for f in ft]):
            return None
        v = (ft[0].dwHighDateTime << 32) | ft[0].dwLowDateTime
        return v / 1e7 - 11644473600  # FILETIME (100 ns desde 1601) → epoch
    finally:
        k.CloseHandle(wintypes.HANDLE(h))


def imagen_proceso(pid) -> str:
    """Nombre del ejecutable del proceso («node.exe»), o "" si no se puede leer."""
    if not pid or os.name != "nt":
        return ""
    from ctypes import wintypes
    k, h = _abrir(pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        tam = wintypes.DWORD(len(buf))
        if not k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, buf, ctypes.byref(tam)):
            return ""
        return Path(buf.value).name
    finally:
        k.CloseHandle(wintypes.HANDLE(h))


IMAGENES_NUESTRAS = {"cmd.exe", "node.exe", "freebuff.exe", "python.exe", "pythonw.exe"}
VENTANA_ARRANQUE_S = 600  # el servidor y freebuff nacen poco después de `inicio`


def pid_nuestro(pid, inicio: str) -> bool:
    """El PID sigue siendo del trabajo: vivo, con imagen nuestra y creado entre `inicio` y unos minutos después.
    Tras días o un reinicio el PID guardado puede ser de otro proceso (Chrome u otro programa…): entonces False."""
    if not pid or not inicio or not pid_vivo(pid):
        return False
    try:
        t0 = time.mktime(time.strptime(inicio, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return False
    creado = creacion_proceso(pid)
    if creado is None or imagen_proceso(pid).lower() not in IMAGENES_NUESTRAS:
        return False
    return t0 - 2 <= creado <= t0 + VENTANA_ARRANQUE_S  # `inicio` va en segundos enteros


def matar_si_nuestro(pid, inicio: str) -> bool:
    """Mata el árbol del PID solo si se confirma que es del trabajo. True si lo mató."""
    if not pid_nuestro(pid, inicio):
        return False
    matar_arbol(pid)
    return True


def matar_arbol(pid):
    """Cierra un proceso y sus hijos por PID exacto (nunca por nombre). Solo para PIDs recién comprobados: el de
    un pty abierto por este mismo proceso o uno que pasó `pid_nuestro`."""
    if pid and pid_vivo(pid):
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)


def descartar_por_cuota(modelo, detalle, catalogo, descartados, pedido="auto"):
    """Apunta `modelo` como descartado por cuota. Si no queda otro modelo gratis (a 0 h), lanza SinModelo con los motivos;
    si queda, lo devuelve."""
    descartados[modelo] = f"cuota ({detalle})"
    m, motivos = elegir_modelo_consola(catalogo, descartados, pedido)
    for k, v in motivos.items():
        descartados.setdefault(k, v)
    if not m:
        raise SinModelo(motivos)
    return m


def _deps():
    try:
        import pyte
        from winpty import PtyProcess
    except ImportError as e:
        raise SystemExit(f"fb.py necesita pywinpty y pyte ({e}). Instala con: "
                         f"python -m pip install --user pywinpty pyte")
    return pyte, PtyProcess


class Pantalla:
    """freebuff en una ConPTY oculta, leído con pyte."""

    def __init__(self, cwd, filas=FILAS, cols=COLS, continuar=None, proxy=None):
        pyte, PtyProcess = _deps()
        exe = shutil.which("freebuff.cmd") or shutil.which("freebuff")
        if not exe:
            raise RuntimeError("no encuentro freebuff en el PATH (npm i -g freebuff)")
        self.screen = pyte.Screen(cols, filas)
        self.stream = pyte.Stream(self.screen)
        self.lock = threading.Lock()
        extra = {}
        if proxy:  # solo el entorno del freebuff de la ConPTY; el de este proceso no se toca
            env = dict(os.environ)
            for k in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
                env[k] = proxy
            env.pop("NO_PROXY", None)
            env.pop("no_proxy", None)
            extra["env"] = env
        self.proc = PtyProcess.spawn(argv_freebuff(exe, cwd, continuar), cwd=str(cwd), dimensions=(filas, cols), **extra)
        self.pid = self.proc.pid
        threading.Thread(target=self._lector, daemon=True).start()

    def _lector(self):
        while self.proc.isalive():
            try:
                datos = self.proc.read(65536)
            except EOFError:
                break
            except Exception:
                time.sleep(0.05)
                continue
            if datos:
                with self.lock:
                    self.stream.feed(datos)

    def texto(self) -> str:
        with self.lock:
            return "\n".join(l.rstrip() for l in self.screen.display)

    def vivo(self) -> bool:
        return self.proc.isalive()

    def tecla(self, nombre, pausa=0.5):
        self.proc.write(TECLAS[nombre])
        time.sleep(pausa)

    def escribir(self, s, pausa=0.8):
        for i in range(0, len(s), 64):
            self.proc.write(s[i:i + 64])
            time.sleep(0.05)
        time.sleep(pausa)

    def esperar(self, cond, seg, intervalo=0.5):
        fin = time.time() + seg
        while time.time() < fin and self.vivo():
            t = self.texto()
            if cond(t):
                return t
            time.sleep(intervalo)
        return None

    def cerrar(self):
        matar_arbol(self.pid)


# --- trabajos

def dir_trabajos() -> Path:
    """Carpeta de trabajos: FB_TRABAJOS, o la de la consola (CONSOLA_FB_TRABAJOS) o ~/.freebuff/trabajos. El servidor
    puede ir lanzado por WMI sin heredar el entorno: por eso `lanzar` le pasa la carpeta con --trabajos."""
    return Path(os.environ.get("FB_TRABAJOS") or os.environ.get("CONSOLA_FB_TRABAJOS")
                or Path.home() / ".freebuff" / "trabajos")


def apuntar_horas(horas) -> None:
    """Deja las horas leídas en ~/.freebuff/horas.json (FB_HORAS en pruebas): el panel de /modelos las enseña sin abrir
    freebuff. Sin horas no toca nada."""
    if horas is None:
        return
    ruta = Path(os.environ.get("FB_HORAS") or Path.home() / ".freebuff" / "horas.json")
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"horas": horas, "leido": int(time.time() * 1000),
                                    "hora": time.strftime("%d-%m %H:%M")}), encoding="utf-8")
    except OSError:
        pass  # el panel dirá «sin leer»; el trabajo sigue


def _leer_json(p: Path):
    for _ in range(10):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.1)
    return {}


def _escribir_json(p: Path, datos):
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    for _ in range(50):  # Windows: un lector o el antivirus pueden tener el archivo abierto un rato
        try:
            os.replace(tmp, p)
            return
        except OSError:
            time.sleep(0.1)
    os.replace(tmp, p)


def _precio_texto(p):
    return "Paid plan" if p == PAGO else f"{p}x"


class Servidor:
    """El proceso separado que maneja freebuff para un trabajo."""

    CADA_S = 2.0  # cada cuánto mira si el otro motor soltó la carpeta (--consola)

    def __init__(self, tid):
        self.dir = dir_trabajos() / tid
        self.ruta_estado = self.dir / "estado.json"
        self.est = _leer_json(self.ruta_estado)
        self.pt = None
        self.sesion = False
        self.catalogo = {}
        self.previas = []
        self.todas = []          # todas las líneas de trabajo emitidas (la respuesta no se pierde si la pantalla se desplaza)
        try:
            self.t_ini = time.mktime(time.strptime(self.est["inicio"], "%Y-%m-%d %H:%M:%S"))
        except (KeyError, TypeError, ValueError):
            self.t_ini = time.time()
        self.n_paso = 0
        self.fallos = {}         # modelo -> veces que falló en este trabajo (a la 2.ª se descarta)
        self.sim_usado = set()   # modelos cuyo primer intento ya fue simulado (simular.json)
        self.sim_pend = None     # (tipo, detalle) de un intento simulado que aún no se ha tratado
        self.tarea_enviada = False  # el encargo ya está en la conversación: después solo se manda «continúa»
        self.horas_fin = None
        self.fases = {}
        self.limite = None
        self.cola_ini = None     # cuándo empezó la cola de freebuff en curso (None = no hay)
        self.cola_prox = 0.0

    def guardar(self, **cambios):
        self.est.update(cambios)
        _escribir_json(self.ruta_estado, self.est)

    def progreso(self, lineas):
        if not lineas:
            return
        hora = time.strftime("%H:%M:%S")
        with open(self.dir / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            for l in lineas:
                f.write(f"{hora} {l.strip()}\n")

    def segundos(self) -> int:
        return int(round(max(0.0, time.time() - self.t_ini)))

    def paso(self, texto):
        """Línea de progreso legible «paso N · qué hace · S s» (S = segundos desde que empezó el trabajo)."""
        self.n_paso += 1
        self.progreso([f"paso {self.n_paso} · {' '.join(str(texto).split())} · {duracion_larga(self.segundos())}"])

    def volcar(self, t=None):
        t = self.pt.texto() if t is None else t
        (self.dir / "pantalla.txt").write_text(t, encoding="utf-8")
        return t

    # selector
    def abrir_selector(self):
        for intento in range(3):  # medido 28-10: a veces el primer «/model» se pierde mientras freebuff aún carga
            self.pt.tecla("ctrl_u", 0.3)
            self.pt.escribir("/model", 0.5)
            self.pt.tecla("enter", 0.5)
            if self.pt.esperar(en_selector, 15, intervalo=0.1):
                return
            self.pt.tecla("esc", 1.0)
        raise RuntimeError("no se abrió el selector de modelos")

    def resaltada(self):
        for _ in range(6):
            f = _fila_cruda(self.pt.texto())
            if f:
                return f
            time.sleep(0.2)
        return None

    def barrer(self, pausa=0.4):
        """Recorre el selector entero (da la vuelta) y apunta nombre y precio de cada modelo."""
        inicio = self.resaltada()
        self.orden_selector = []  # los modelos en el orden en que «arriba» los va resaltando
        if inicio:
            self._anotar(nombre_modelo(inicio[0]), precio(inicio[1]))
            self.orden_selector.append(nombre_modelo(inicio[0]))
        for _ in range(45):
            self.pt.tecla("arriba", pausa)
            f = self.resaltada()
            if not f:
                continue
            if inicio is None:
                inicio = f
            elif f[0] == inicio[0]:
                break
            self._anotar(nombre_modelo(f[0]), precio(f[1]))
            if nombre_modelo(f[0]) not in self.orden_selector:
                self.orden_selector.append(nombre_modelo(f[0]))
        self.guardar(catalogo={k: _precio_texto(v) for k, v in self.catalogo.items()})

    def _anotar(self, nombre, p, pantalla=None):
        """Apunta un precio leído. None (no se vio la línea de precio) NO entra al catálogo; si un modelo ya apuntado sale ahora con
        otro precio, queda en `contradicho` (la lectura no es fiable). El primer precio visto manda en el catálogo."""
        if p is None:
            self.dudosos = getattr(self, "dudosos", 0) + 1
            try:  # para diagnosticar después qué dibujó freebuff
                (self.dir / "selector_dudoso.txt").write_text(f"{nombre}\n{pantalla or self.pt.texto()}\n", encoding="utf-8")
            except OSError:
                pass
            return False
        if nombre in self.catalogo and self.catalogo[nombre] != p:
            if not hasattr(self, "contradicho"):
                self.contradicho = set()
            self.contradicho.add(nombre)
        self.catalogo.setdefault(nombre, p)
        return True

    def precios_previos(self, horas=6):
        """{modelo: mayor precio > 0 (o PAGO) visto en el catálogo guardado de los trabajos de las últimas `horas` h}. Sirve para
        desconfiar de una lectura que dice 0x de lo que hace nada valía 1x, 4x o Paid plan."""
        res = {}
        try:
            carpetas = sorted(p for p in dir_trabajos().iterdir() if p.is_dir() and p != self.dir)[-40:]
        except OSError:
            return res
        limite = time.time() - horas * 3600
        for d in carpetas:
            try:
                if (d / "estado.json").stat().st_mtime < limite:
                    continue
            except OSError:
                continue
            cat = (_leer_json(d / "estado.json") or {}).get("catalogo") or {}
            for m, txt in cat.items():
                p = precio_de_texto(txt)
                if p and p > res.get(m, 0):
                    res[m] = p
        return res

    def incoherentes(self):
        """Modelos del catálogo cuya lectura no es fiable: salen 0x y antes valían más, o dieron dos precios distintos."""
        res = incoherencias(self.catalogo, self.precios_previos())
        for m in getattr(self, "contradicho", ()):
            res.setdefault(m, self.catalogo.get(m))
        return res

    def lectura_precio(self, nombre):
        """Precio de `nombre` con su fila resaltada, leído dos veces seguidas (la pantalla ya está quieta). None si no sale la
        fila, no se ve el precio o las dos lecturas no coinciden."""
        for _ in range(3):
            a = self.resaltada()
            time.sleep(0.2)
            b = self.resaltada()
            if a and b and nombre_modelo(a[0]) == nombre and nombre_modelo(b[0]) == nombre:
                pa, pb = precio(a[1]), precio(b[1])
                if pa is None or pb is None:
                    self._anotar(nombre, None)
                return pa if pa == pb else None
            time.sleep(0.3)
        return None

    def ir_a(self, nombre):
        orden = getattr(self, "orden_selector", None) or []
        f0 = self.resaltada() if orden else None
        if f0 and nombre_modelo(f0[0]) in orden and nombre in orden and nombre_modelo(f0[0]) != nombre:
            # el selector da la vuelta: se va por el lado corto (medido 29-10: 45 pulsaciones de 0,4 s era lo más lento de un cambio)
            i, j, n = orden.index(nombre_modelo(f0[0])), orden.index(nombre), len(orden)
            arriba, abajo = (j - i) % n, (i - j) % n
            for _ in range(abajo if abajo < arriba else arriba):
                self.pt.tecla("abajo" if abajo < arriba else "arriba", 0.3)
        for _ in range(45):
            f = self.resaltada()
            if f and nombre_modelo(f[0]) == nombre:
                if self.est.get("consola") and nombre in MODELOS_0H:
                    # nunca se elige un modelo sin dos lecturas independientes de 0x en esta misma apertura del selector:
                    # la 1.ª con la pantalla quieta, la 2.ª tras salir de la fila y volver (se redibuja entera)
                    p1 = self.lectura_precio(nombre)
                    p2 = None
                    if p1 == 0:
                        self.pt.tecla("abajo", 0.4)
                        self.pt.tecla("arriba", 0.4)
                        p2 = self.lectura_precio(nombre)
                    if p1 != 0 or p2 != 0:
                        malo = next((p for p in (p1, p2) if p not in (0, None)), None)
                        self.precio_mal = malo
                        if malo is not None:
                            self.catalogo[nombre] = malo
                            self._guardar_catalogo()
                        else:
                            self.motivo_ir = "precio dudoso (no se lee su 0x dos veces seguidas)"
                            self.progreso([f"precio dudoso: no mando la tarea con {nombre} (no se lee su 0x dos veces seguidas)"])
                        self.pt.tecla("esc", 1.0)
                        return False
                    self.catalogo[nombre] = 0
                    self._guardar_catalogo()
                self.pt.tecla("enter", 1.5)
                return self.pt.esperar(lambda t: not en_selector(t), 10, intervalo=0.1) is not None
            self.pt.tecla("arriba", 0.4)
        self.pt.tecla("esc", 1.0)
        return False

    def _guardar_catalogo(self):
        self.guardar(catalogo={k: _precio_texto(v) for k, v in self.catalogo.items()})

    def localizar(self, nombre):
        """Recorre el selector buscando `nombre` SIN elegirlo y apunta su precio en el catálogo (y lo guarda: lo que se elige
        sale siempre en el catálogo de este trabajo). True si lo ve."""
        for _ in range(45):
            f = self.resaltada()
            if f and nombre_modelo(f[0]) == nombre:
                if self._anotar(nombre, precio(f[1])):
                    self._guardar_catalogo()
                    return True
            self.pt.tecla("arriba", 0.4)
        return False

    def buscar_candidatos(self, pedido, descartados):
        """--consola: si un candidato no salió en el barrido, lo busca directo (hasta 2 barridos y 2 búsquedas) antes
        de descartarlo. Lo hallado entra al catálogo con su precio: elegir_modelo_consola decide después."""
        candidatos = ([pedido] if pedido and pedido != "auto" else []) + [m for m in modelos_en_orden() if m != pedido]

        def faltan():  # solo los que faltan ANTES del primer candidato ya usable (a los demás no hace falta ni buscarlos)
            res = []
            for c in candidatos:
                if c in descartados:
                    continue
                if c not in self.catalogo:
                    res.append(c)
                elif self.catalogo[c] != PAGO and (c not in MODELOS_0H or self.catalogo[c] == 0):
                    break
            return res
        # un candidato que el barrido no vio: UN barrido más, sumando a lo ya leído (medido 29-10: buscar cada uno con localizar() más
        # un 2.º barrido lento eran 75 s de silencio); si sigue sin salir, se descarta
        if faltan():
            self.pt.tecla("esc", 1.0)
            self.abrir_selector()
            self.barrer(pausa=0.5)
        for c in faltan():
            descartados[c] = "no sale en el selector (2 barridos)"

    def elegir(self, horas):
        """Deja elegido el modelo pedido o el de la escalera. Devuelve su nombre."""
        pedido = self.est.get("modelo_pedido") or "auto"
        descartados = self.est.setdefault("descartados", {})
        self.abrir_selector()
        if pedido != "auto":
            if not self.ir_a(pedido):
                raise RuntimeError(f"el modelo «{pedido}» no sale en el selector")
            return pedido
        if not self.catalogo:
            self.barrer()
        for m in ESCALERA:
            if m in descartados:
                continue
            if m not in self.catalogo:
                descartados[m] = "no sale en el selector"
            elif self.catalogo[m] == PAGO:
                descartados[m] = "Paid plan"
            elif horas is not None and self.catalogo[m] > horas:
                descartados[m] = f"cuesta {self.catalogo[m]}x y quedan {horas} h"
        m = elegir_modelo(self.catalogo, horas, descartados)
        self.guardar(descartados=descartados)
        if not m:
            self.pt.tecla("esc", 1.0)
            raise RuntimeError("ningún modelo de la escalera disponible")
        if not self.ir_a(m):
            raise RuntimeError(f"no pude elegir «{m}» en el selector")
        return m

    def elegir_consola(self):
        """Como `elegir`, pero solo el modelo que fijó el usuario o los de MODELOS_0H. Sin ninguno: SinModelo."""
        with Latido(self, "leyendo modelos"):
            return self._elegir_consola()

    def _elegir_consola(self):
        pedido = self.est.get("modelo_pedido") or "auto"
        descartados = self.est.setdefault("descartados", {})
        while True:
            self.abrir_selector()
            if not self.catalogo:
                self.barrer()
            self._comprobar_coherencia(descartados)
            excl = self.sim_excluidos()  # retirados por la simulación: se saltan sin apuntarlos
            efectivos = {**descartados, **{x: "retirado (simulado)" for x in excl}}
            self.buscar_candidatos(pedido, efectivos)
            m, motivos = elegir_modelo_consola(self.catalogo, efectivos, pedido)
            motivos = {k: v for k, v in motivos.items() if k not in excl}
            for k, v in {**{k: v for k, v in efectivos.items() if k not in excl}, **motivos}.items():
                descartados.setdefault(k, v)
            self.guardar(descartados=descartados)
            if not m:
                self.pt.tecla("esc", 1.0)
                raise SinModelo(motivos)
            self.precio_mal = self.motivo_ir = None
            if self.ir_a(m):
                return m
            descartados[m] = (f"cuesta {_precio_texto(self.precio_mal)}" if self.precio_mal is not None
                              else self.motivo_ir or "no pude elegirlo en el selector")

    def _comprobar_coherencia(self, descartados):
        """Si un modelo que ya se vio de pago (o ≥ 1x) sale ahora a 0x, o dio dos precios distintos, el catálogo no vale: se relee el
        selector entero una vez; si sigue incoherente no se elige ningún modelo (SinModelo con «precio dudoso»)."""
        malos = self.incoherentes()
        if malos and not getattr(self, "_relectura", False):
            self._relectura = True
            self.progreso([f"precio dudoso: {_resumen_incoherencias(malos)}: releo el selector"])
            self.pt.tecla("esc", 1.0)
            self.catalogo.clear()
            self.contradicho = set()
            self.abrir_selector()
            self.barrer(pausa=0.5)
            malos = self.incoherentes()
        if malos:
            motivo = f"precio dudoso ({_resumen_incoherencias(malos)})"
            self.progreso([f"precio dudoso: no elijo ningún modelo nuevo: {_resumen_incoherencias(malos)}"])
            self.pt.tecla("esc", 1.0)
            raise SinModelo({m: motivo for m in MODELOS_0H if m not in descartados} or {MODELOS_0H[0]: motivo})

    def _guarda_envio(self, modelo):
        """Última guarda de --consola antes de escribir la tarea: horas del saldo leídas, el modelo está en MODELOS_0H y el pie de
        freebuff dice ese modelo. Si algo falla no se manda nada (Frenado/PrecioDudoso) y queda una línea en progreso.log."""
        if self.est.get("horas_inicio") is None:
            self.progreso([f"precio dudoso: no mando la tarea con {modelo} (no pude leer las horas del saldo)"])
            raise Frenado("no pude leer las horas del saldo: no mando la tarea")
        if modelo not in MODELOS_0H:
            self.progreso([f"precio dudoso: no mando la tarea con {modelo} (no está en la lista de 0 h)"])
            raise PrecioDudoso(modelo, "no está en la lista de 0 h")
        pantalla = self.pt.esperar(lambda t: modelo_en_pie(t) is not None, 3)
        visto = modelo_en_pie(pantalla) if pantalla else None
        if visto != modelo:
            if pantalla and en_selector(pantalla):
                self.pt.tecla("esc", 1.0)
            motivo = f"el pie de freebuff dice «{visto}»" if visto else "el pie de freebuff no se lee"
            self.progreso([f"precio dudoso: no mando la tarea con {modelo} ({motivo})"])
            raise PrecioDudoso(modelo, motivo)

    def enviar(self, tarea):
        self.pt.tecla("ctrl_u", 0.3)
        self.pt.escribir(tarea, 1.0)
        antes = self.pt.texto()
        self.base = antes  # T17: lo que ya había en pantalla no cuenta como salido del modelo actual
        self.t_envio = time.time()
        # el progreso de este trabajo solo cuenta lo que pasa DESPUÉS de mandar su mensaje (con --continue la pantalla
        # trae los pasos de la tarea anterior de la conversación)
        self.previas = lineas_trabajo(antes, tarea=self.est.get("tarea"))
        self.pt.tecla("enter", 1.5)
        self.sesion = True
        return antes

    # --- simular.json: fallos provocados a propósito (solo pruebas, en una copia)
    def _archivo_simular(self):
        """simular.json de la carpeta de trabajos (la de este servidor o CONSOLA_FB_TRABAJOS): lo lee fb.py y no el
        entorno, porque el servidor puede ir lanzado por WMI y no hereda variables."""
        carpetas = [dir_trabajos()]
        if os.environ.get("CONSOLA_FB_TRABAJOS"):
            carpetas.append(Path(os.environ["CONSOLA_FB_TRABAJOS"]))
        for d in carpetas:
            if (d / "simular.json").is_file():
                return d / "simular.json"
        return None

    def _estado_sim(self):
        """(ruta del estado, estado) de lo simulado: retirados y cuotas ya gastadas, en simulado_estado.json junto a
        simular.json. Solo cuenta mientras exista simular.json y tenga el mismo contenido (otro simular.json empieza de
        cero); no toca el estado real."""
        ruta = self._archivo_simular()
        if not ruta:
            return None, {}
        import hashlib
        huella = hashlib.sha1(ruta.read_bytes()).hexdigest()
        arch = ruta.parent / "simulado_estado.json"
        est = _leer_json(arch) if arch.is_file() else {}
        if not isinstance(est, dict) or est.get("huella") != huella:
            est = {"huella": huella, "retirados": {}, "cuota_usada": []}
        return arch, est

    def sim_excluidos(self):
        """Modelos que la simulación dio por retirados en un trabajo anterior: no se vuelven a usar (ni se apuntan)."""
        return set(self._estado_sim()[1].get("retirados") or {})

    def _simular(self, modelo):
        """(tipo, detalle) si simular.json hace fallar este intento sin llamar al modelo: {"cuota": "<modelo>",
        "espera_s": 5} (el primer intento de ese modelo da 429), {"retirado": "<modelo>"} (410, siempre),
        {"todos": true} (todos dan 429 siempre). Sin archivo, None."""
        ruta = self._archivo_simular()
        cfg = _leer_json(ruta) if ruta else {}
        if not isinstance(cfg, dict) or not cfg:
            return None
        espera = cfg.get("espera_s", 3)
        if cfg.get("todos") and cfg.get("tras_pasos") and self.n_paso < int(cfg["tras_pasos"]):
            return None  # el modelo trabaja de verdad hasta tras_pasos pasos (ver corte_sim)
        if cfg.get("todos"):
            return "cuota", f"429 simulado (todos): Please retry in {espera}s"
        arch, est = self._estado_sim()
        if cfg.get("retirado") == modelo:
            est["retirados"][modelo] = "410 simulado: model retired"
            _escribir_json(arch, est)
            return "retirado", "410 simulado: model retired"
        if cfg.get("cuota") == modelo and modelo not in self.sim_usado and modelo not in est["cuota_usada"]:
            self.sim_usado.add(modelo)
            est["cuota_usada"].append(modelo)
            _escribir_json(arch, est)
            return "cuota", f"429 simulado: Quota exceeded. Please retry in {espera}s"
        return None

    def corte_sim(self):
        """{"todos": true, "tras_pasos": N}: ya hubo N pasos reales, desde aquí todo da cuota simulada (reintentos incluidos)."""
        ruta = self._archivo_simular()
        cfg = _leer_json(ruta) if ruta else {}
        if isinstance(cfg, dict) and cfg.get("todos") and cfg.get("tras_pasos") and self.n_paso >= int(cfg["tras_pasos"]) \
                and not self.sim_pend:
            return "cuota", f"429 simulado tras {cfg['tras_pasos']} pasos: Please retry in {cfg.get('espera_s', 3)}s"
        return None

    def mandar(self, modelo):
        """Manda al modelo el encargo (la 1.ª vez) o «continúa» (la conversación ya lo tiene). Con simular.json el
        intento falla sin llamar al modelo y el encargo queda sin enviar. Devuelve la pantalla de antes."""
        sim = self._simular(modelo)
        if sim:
            self.sim_pend = sim
            self.progreso([f"simulado: {modelo} devolvió {sim[1].split(' ')[0]}"])
            self.base = self.pt.texto()
            return self.base
        if self.est.get("consola"):
            self._guarda_envio(modelo)
        antes = self.enviar(MENSAJE_CONTINUAR if self.tarea_enviada else self.est["tarea"])
        self.tarea_enviada = True
        return antes

    def emitir(self, t, final=False):
        actuales = lineas_trabajo(t, tarea=self.est.get("tarea"))
        estables = actuales if final else actuales[:-1]  # la última puede estar escribiéndose
        nuevas = nuevas_lineas(self.previas, estables)
        consola = bool(self.est.get("consola"))
        if consola:  # «• Create x» -> «paso N · Create x · S s»; el texto del asistente va tal cual
            salida = []
            for l in nuevas:
                if l.strip().startswith("• ") and l.strip()[2:].strip().lower().startswith("thinking"):
                    continue  # el pensamiento del modelo (en inglés) no es un paso
                if l.strip().startswith("• "):
                    self.n_paso += 1
                    salida.append(f"paso {self.n_paso} · {' '.join(l.strip()[2:].split())} · {duracion_larga(self.segundos())}")
                # el texto crudo del asistente (pensamiento en inglés, tablas rotas) no va al progreso: solo pasos;
                # sigue en self.todas como respaldo de la respuesta
            self.progreso(salida)
        else:
            self.progreso(nuevas)
        if consola:
            previos = list(self.est.get("archivos_segun_motor") or [])
            nuevos = [w for w in archivos_escritos(nuevas, self.est.get("cwd")) if w not in previos]
            if nuevos:
                self.guardar(archivos_segun_motor=previos + nuevos)
        self.previas.extend(nuevas)  # historia emitida: la pantalla siempre enseña su cola más lo nuevo
        self.todas.extend(nuevas)

    def _leer_chat(self):
        """(id, mensajes) del chat de ESTE trabajo (también si continúa otra conversación); cuando lo halla, apunta su id."""
        cid, ms = localizar_chat(self.est["cwd"], self.est["tarea"], self.t_ini)
        if cid and self.est.get("chat_id") != cid:
            self.guardar(chat_id=cid)
        return cid, ms

    def chat_terminado(self):
        """True si el chat de freebuff ya trae la respuesta COMPLETA a lo último que mandó este trabajo (el último mensaje es
        del asistente, isComplete, con texto y creado después del envío). Es la señal de fin: no hace falta que la pantalla
        se quede quieta."""
        if getattr(self, "t_envio", None) is None:
            return False
        cid, ms = self._leer_chat()
        if not ms or not isinstance(ms[-1], dict) or ms[-1].get("variant") != "ai" or not chat_completo(ms):
            return False
        mm = re.match(r"ai-(\d+)", str(ms[-1].get("id", "")))
        if not mm or int(mm.group(1)) / 1000 < self.t_envio - 2:
            return False
        return bool(respuesta_de_chat(ms, self.est["tarea"]))

    def datos_chat(self):
        """(respuesta, escrituras fuera de la carpeta, momento) según los datos de freebuff (chat-messages.json). Espera a
        que esté completo hasta 15 s si el chat existe; (None, [], None) si no se localiza (respaldo: la pantalla)."""
        cwd = self.est["cwd"]
        fin = time.time() + 15
        sin_chat = time.time() + 3  # el chat aún puede no estar escrito
        while True:
            cid, ms = self._leer_chat()
            if ms is not None and (chat_completo(ms) or time.time() > fin):
                self.cmds_terminal = comandos_terminal(ms, self.est["tarea"])
                seguras, dudosas = escrituras_terminal(ms, self.est["tarea"], cwd)
                fuera = escrituras_fuera(ms, self.est["tarea"], cwd)
                self.fuera_dudosas = dudosas
                return (respuesta_de_chat(ms, self.est["tarea"]), fuera + [x for x in seguras if x not in fuera],
                        momento_respuesta(ms, self.est["tarea"]))
            if time.time() > (fin if ms is not None else sin_chat):
                return None, [], None
            time.sleep(0.5)

    def respuesta(self, t):
        """Respuesta final entera: la de la pantalla o, si la pantalla se desplazó y perdió el principio, la que sale
        de las líneas emitidas (la más larga)."""
        pantalla = respuesta_final(t)
        acum = respuesta_de_lineas(self.todas)
        n = lambda x: len([l for l in x.splitlines() if l.strip()])  # noqa: E731
        return acum if n(acum) > n(pantalla) else pantalla

    def cerrar_sesion(self):
        if self.sesion and self.pt and self.pt.vivo():
            self.pt.tecla("ctrl_u", 0.3)
            self.pt.escribir("/end-session", 1.0)
            self.pt.tecla("enter", 1.0)
            t = self.pt.esperar(sesion_cerrada, 30)
            self.volcar()
            self.est["sesion_cerrada"] = t is not None
            h = self.pt.esperar(lambda x: horas_restantes(x) is not None, 8)
            if h is not None:  # el saldo que enseña la pantalla al acabar (para cruzarlo con el de antes)
                self.horas_fin = horas_restantes(h)
                apuntar_horas(self.horas_fin)
        if self.pt:
            self.pt.cerrar()

    def nueva_sesion(self):
        """Cierra la sesión de freebuff (/end-session) para que el siguiente intento empiece una sesión nueva; la
        conversación sigue (freebuff la guarda). Si no hay sesión abierta, no hace nada."""
        if not self.sesion:
            return
        self.pt.tecla("esc", 0.5)
        self.pt.tecla("ctrl_u", 0.3)
        self.pt.escribir("/end-session", 1.0)
        self.pt.tecla("enter", 1.0)
        self.pt.esperar(sesion_cerrada, 30)
        self.volcar()
        self.sesion = False

    # --- cuota / saturación / retirado a media tarea
    def _esperar_cuota(self, modelo, segundos, tipo):
        """Espera `segundos` con cuenta atrás legible cada CUENTA_S s en progreso.log. False si se pidió parar."""
        t_ini = time.time()
        fin = t_ini + segundos
        self.guardar(fase="esperando", espera={"modelo": modelo, "segundos": segundos, "motivo": tipo,
                                              "hasta": time.strftime("%H:%M:%S", time.localtime(fin))})
        proximo = t_ini
        parado = False
        while True:
            ahora = time.time()
            if (self.dir / "parar").exists():
                parado = True
                break
            if ahora >= proximo:
                quedan = max(0, int(round(fin - ahora)))
                self.progreso([f"esperando: {modelo} pidió esperar {dur_espera(segundos)} por {tipo} · quedan {dur_espera(quedan)}"])
                proximo += CUENTA_S
            if ahora >= fin:
                break
            time.sleep(min(0.25, max(0.01, fin - ahora)))
        gastado = time.time() - t_ini
        self.limite += gastado  # la espera no cuenta contra el plazo del trabajo
        self.guardar(fase="trabajando", espera=None,
                     espera_cuota_s=round(float(self.est.get("espera_cuota_s") or 0) + gastado, 1))
        return not parado

    def _texto_cola_chat(self):
        """El texto del último mensaje del asistente de ESTE envío según chat-messages.json (la cola de freebuff sale ahí como
        «razonamiento» aunque la pantalla no la enseñe: n1 del 29-10 esperó 37 s sin que la pantalla dijera nada). Solo si el
        archivo cambió desde la última lectura. "" si no hay chat o aún no hay mensaje de este envío."""
        t_envio = getattr(self, "t_envio", None)
        if t_envio is None:
            return ""
        try:
            d = dir_chats(self.est["cwd"])
            cid = self.est.get("chat_id")
            cand = [d / cid / "chat-messages.json"] if cid else [c / "chat-messages.json" for c in d.iterdir()] if d.is_dir() else []
            cand = [c for c in cand if c.is_file()]
            if not cand:
                return ""
            p = max(cand, key=lambda c: c.stat().st_mtime)
            mt = p.stat().st_mtime
            if mt < t_envio - 5:
                return ""
            if getattr(self, "_cola_chat_mt", None) == (str(p), mt):
                return getattr(self, "_cola_chat_txt", "")
            ms = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        txt = ""
        for m in reversed(ms):
            mm = re.match(r"ai-(\d+)", str(m.get("id", ""))) if isinstance(m, dict) and m.get("variant") == "ai" else None
            if mm:
                if int(mm.group(1)) / 1000 >= t_envio - 2:
                    txt = " ".join(str(b.get("content", "")) for b in _bloques(m.get("blocks")) if b.get("type") == "text")
                break
        self._cola_chat_mt, self._cola_chat_txt = (str(p), mt), txt
        return txt

    def _vigilar_cola(self, modelo, nuevo):
        """La cola propia de freebuff para los modelos gratis: cuenta atrás legible en progreso.log y su tiempo suma a
        espera_cuota_s (es espera por capacidad, no trabajo). Devuelve "larga" si promete más de ESPERA_TOPE_S."""
        q = estado_cola(nuevo) or estado_cola(self._texto_cola_chat())
        ahora = time.time()
        if q:
            puesto, seg = q
            if (seg > ESPERA_TOPE_S or puesto > COLA_PUESTO_MAX) and self._hay_otro(modelo):
                self._cerrar_cola(ahora)
                return "larga"
            if self.cola_ini is None:
                self.cola_ini, self.cola_prox = ahora, 0.0
            if ahora - self.cola_ini > COLA_MAX_S and self._hay_otro(modelo):
                self._cerrar_cola(ahora)
                return "larga"
            if ahora >= self.cola_prox:
                if seg != getattr(self, "cola_seg", None):  # freebuff dio tiempo nuevo
                    self.cola_seg = seg
                    self.progreso([f"esperando: {modelo} en la cola de freebuff (puesto #{puesto}) · quedan {dur_espera(seg)}"])
                else:  # su «quedan» está congelado: se cuenta lo que llevamos esperando
                    self.progreso([f"esperando: {modelo} en la cola de freebuff (puesto #{puesto}) · llevas {dur_espera(int(ahora - self.cola_ini))} esperando"])
                self.cola_prox = ahora + CUENTA_S
        else:
            self._cerrar_cola(ahora)
        return None

    def _hay_otro(self, modelo):
        """¿Queda otro modelo de 0 h sin descartar al que cambiar? (con catálogo leído, solo si sigue a 0 h)"""
        desc = self.est.get("descartados") or {}
        return any(m != modelo and m not in desc and (not self.catalogo or self.catalogo.get(m) == 0) for m in MODELOS_0H)

    def _cerrar_cola(self, ahora):
        if self.cola_ini is None:
            return
        gastado = max(0.0, ahora - self.cola_ini)
        self.cola_ini = None
        self.cola_seg = None
        self.limite += gastado  # la cola no cuenta contra el plazo
        self.guardar(espera_cuota_s=round(float(self.est.get("espera_cuota_s") or 0) + gastado, 1))

    def _fallo_free(self, modelo, tipo, detalle):
        """Un modelo a 0 h falló a media tarea (tipo: cuota | saturado | retirado | claude | horas). La 1.ª vez espera lo que
        diga el aviso (tope 120 s; sin número, 20 s) y reintenta el mismo con la MISMA conversación; a la 2.ª, o si
        está retirado, cae a Claude o pide horas, lo descarta y sigue el siguiente de 0 h. Sin ninguno: SinModelo.
        Devuelve el modelo con el que sigue (ya elegido en una sesión nueva)."""
        desc = self.est.setdefault("descartados", {})
        pedido = self.est.get("modelo_pedido") or "auto"
        self.fallos[modelo] = self.fallos.get(modelo, 0) + 1
        corto = limpiar_motivo(str(detalle).replace("Error", "", 1) if tipo == "saturado" else detalle)
        definitivo = tipo in ("retirado", "claude", "horas", "cola", "saturado", "inutil") or self.fallos[modelo] >= 2
        if (tipo in ("cola", "saturado") or (tipo == "cuota" and definitivo)) and self._archivo_simular() is None and "simulad" not in str(detalle):
            apuntar_rapidez(modelo, enfriar_s=ENFRIAR_S)  # los trabajos siguientes no vuelven a esperar por él
        if not definitivo:
            etiqueta = "saturación" if tipo == "saturado" else "cuota"
            self.paso(f"{modelo} dio {etiqueta}: espero y reintento en la misma conversación")
            if not self._esperar_cuota(modelo, espera_pedida(detalle), etiqueta):
                return None
        else:
            que = {"retirado": "retirado", "claude": "cayó a un modelo de Anthropic (bloqueado)",
                   "horas": "pidió gastar horas (no confirmado)", "saturado": "no disponible",
                   "cola": "con cola demasiado larga", "inutil": "no dio una respuesta útil"}.get(tipo, "sin cuota")
            desc[modelo] = (f"no disponible: {corto}" if tipo in ("saturado", "cola") else
                            f"retirado ({corto})" if tipo == "retirado" else
                            f"{que} ({corto})" if tipo in ("claude", "horas", "inutil") else f"cuota ({corto})")
            self.guardar(descartados=desc)
            self.progreso([f"{modelo} {que}: pruebo otro modelo gratis"])
        self.nueva_sesion()
        nuevo = self.elegir_consola()  # sin ninguno: SinModelo -> servir lo deja parado con aviso
        self.guardar(modelo=nuevo, descartados=desc)
        self.paso(f"modelo: {nuevo}")
        return nuevo

    def _aviso_parado(self, motivo):
        """Estado parado/sin modelo: aviso de UNA línea en estado.json y final.md con el aviso y lo que llevaba hecho."""
        motivo = " ".join(str(motivo).split())
        hecho = sin_razonamiento(self.todas)[-40:]
        cuerpo = motivo + "\n"
        if hecho:
            cuerpo += "\nLo que llevaba hecho:\n" + "\n".join(hecho) + "\n"
        (self.dir / "final.md").write_text(cuerpo, encoding="utf-8")

    def servir(self):
        self.guardar(servidor_pid=os.getpid(), servidor_creado=creacion_proceso(os.getpid()), fase="arrancando")
        final = "error"
        consola = bool(self.est.get("consola"))
        if consola:
            self.guardar(archivos_segun_motor=list(self.est.get("archivos_segun_motor") or []),
                         espera_cuota_s=float(self.est.get("espera_cuota_s") or 0))
        comun = antes_arch = antes_chats = None
        sin_lista = False
        try:
            if consola:
                comun = _comun()
                cwd = self.est["cwd"]

                def aviso(texto):
                    self.guardar(fase="esperando")
                    self.progreso([texto])

                comun.esperar_carpeta(cwd, "freebuff", self.est["id"], os.getpid(), aviso, cada_s=self.CADA_S)
                self.guardar(fase="arrancando")
                antes_arch, motivo_lista = comun.instantanea_limitada(cwd)
                if antes_arch is None:  # carpeta enorme o el home: no se listan los cambios
                    aviso_c = comun.aviso_carpeta("freebuff", motivo_lista)
                    self.guardar(aviso_carpeta=aviso_c)
                    self.progreso([aviso_c])
                    sin_lista = True
                antes_chats = listar_chats(cwd)
                self.antes_chats = antes_chats
            final = self._trabajar()
        except SinModelo as e:
            motivo = " ".join(f"sin modelo gratis: {e.resumen()}".split())
            self.guardar(aviso=motivo, descartados=e.motivos)
            self.progreso([motivo if consola else f"[fb] {motivo}"])
            if consola:
                self._aviso_parado(motivo)
            else:
                (self.dir / "final.md").write_text(motivo + "\n", encoding="utf-8")
            final = "parado"
        except Frenado as e:
            self.guardar(aviso=str(e))
            self.progreso([str(e)])
            self._aviso_parado(str(e))
            final = "parado"
        except SinRed as e:
            self.guardar(aviso=str(e))
            self.progreso([str(e)])
            (self.dir / "final.md").write_text(str(e) + "\n", encoding="utf-8")
            final = "error"
        except Exception as e:  # noqa: BLE001  (el estado lo cuenta; nunca queda colgado)
            self.guardar(error=f"{type(e).__name__}: {e}")
            final = "error"
        finally:
            self.guardar(fase="cerrando")
            extra = {}
            try:
                if consola:
                    extra["consola"] = True
                    if sin_lista:
                        extra["archivos_cambiados"] = None
                    if antes_arch is not None:
                        despues, _m = comun.instantanea_limitada(self.est["cwd"])
                        extra["archivos_cambiados"] = comun.cambiados(antes_arch, despues) if despues is not None else None
                    if antes_arch is not None or sin_lista:
                        extra["sesion"] = descubrir_sesion(antes_chats, listar_chats(self.est["cwd"]),
                                                           self.est.get("continuar"), cwd=self.est["cwd"])
                        if extra["sesion"]:  # consola.py usa --continuar solo si el cwd guardado coincide
                            extra["sesion_dir"] = str(dir_chats(self.est["cwd"]) / str(extra["sesion"]))
                            extra["sesion_cwd"] = comun.normalizar(self.est["cwd"])
                    # el resultado se publica ya: la pestaña no espera a que freebuff cierre su sesión (≤ 30 s)
                    try:
                        self.progreso([f"terminó en {duracion_larga(time.time() - self.t_ini)}"])
                    except OSError:
                        pass
                    self.guardar(estado=final, fase="cerrando", fin=time.strftime("%Y-%m-%d %H:%M:%S"),
                                 segundos=self.segundos(), **extra)
            except Exception as e:  # noqa: BLE001
                self.est.setdefault("error", f"{type(e).__name__}: {e}")
            try:
                self.cerrar_sesion()
            finally:
                if self.pt and self.pt.vivo():
                    time.sleep(1)
                    self.pt.cerrar()
                try:
                    if consola and comun:
                        comun.soltar_carpeta(self.est["cwd"], self.est["id"])
                finally:
                    cierre = {"horas_fin": self.horas_fin} if consola else {}
                    self.guardar(estado=final, fase="fin", fin=time.strftime("%Y-%m-%d %H:%M:%S"), **extra, **cierre)

    def leer_horas(self, casa):
        """Horas del saldo que enseña freebuff: las de la pantalla de inicio o, si aún no salen, las que aparezcan en 20 s."""
        h = horas_restantes(casa)
        if h is None:
            t = self.pt.esperar(lambda x: horas_restantes(x) is not None, 20)
            h = horas_restantes(t) if t else None
        return h

    def _trabajar(self):
        consola = bool(self.est.get("consola"))
        self.limite = time.time() + float(self.est.get("plazo_min", 50)) * 60
        if consola:
            self.paso("abre freebuff")
        self.pt = Pantalla(self.est["cwd"], continuar=self.est.get("continuar"), proxy=self.est.get("proxy"))
        self.guardar(freebuff_pid=self.pt.pid)
        with Latido(self, "abriendo freebuff"):
            casa = self.pt.esperar(en_casa, 90, intervalo=0.1)
            if not casa:
                self.volcar()
                raise RuntimeError("freebuff no llegó a la pantalla de inicio")
            time.sleep(2)
            casa = self.volcar()
        if consola and not self.est.get("proxy") and sin_red(casa, self.est["tarea"]):
            raise SinRed(AVISO_SIN_RED)
        if consola:  # sin red o proxy que corta desde el arranque («Can't reach Freebuff's servers»): sin cuota
            linea = cuota_red(casa, self.est["tarea"], bool(self.est.get("proxy")))
            if linea:
                pedido = self.est.get("modelo_pedido") or "auto"
                modelo0 = pedido if pedido != "auto" else MODELOS_0H[0]
                self.progreso([f"{modelo0} sin cuota: pruebo otro modelo gratis"])
                descartar_por_cuota(modelo0, linea, {m: 0 for m in [modelo0, *MODELOS_0H]},
                                    self.est.setdefault("descartados", {}), pedido)
        with Latido(self, "leyendo el saldo"):
            horas = self.leer_horas(casa) if consola else horas_restantes(casa)
        apuntar_horas(horas)
        self.guardar(horas_inicio=horas, fase="eligiendo")
        if consola and horas is None:  # sin saldo a la vista no se puede saber qué cuesta nada: no se manda
            self.progreso(["precio dudoso: no mando la tarea (no pude leer las horas del saldo)"])
            raise Frenado("no pude leer las horas del saldo: no mando la tarea")
        tarea = self.est["tarea"]
        modelo = self.elegir_consola() if consola else self.elegir(horas)
        self.guardar(modelo=modelo, fase="trabajando")
        if consola:
            self.paso(f"modelo: {modelo}")
        else:
            self.progreso([f"[fb] modelo: {modelo}"])
        if consola:
            while True:
                try:
                    antes = self.mandar(modelo)
                    break
                except PrecioDudoso as e:  # el pie no confirma el modelo: se pasa al siguiente (o SinModelo si no queda ninguno)
                    self.est.setdefault("descartados", {})[modelo] = limpiar_motivo(e.motivo)
                    self.guardar(descartados=self.est["descartados"])
                    modelo = self.elegir_consola()
                    self.guardar(modelo=modelo)
                    self.paso(f"modelo: {modelo}")
            if not self.sim_pend:
                self.paso("manda la tarea")
        else:
            antes = self.enviar(tarea)
            self.tarea_enviada = True
        estable = 0
        intentos, ocioso, ignorar = 1, 0, 0  # T15: error del modelo (solo --consola): 1 reintento
        while True:
            time.sleep(SONDEO_S)
            if not self.pt.vivo():
                raise RuntimeError("freebuff se cerró solo")
            t = self.volcar()
            if self.sim_pend:  # intento simulado (simular.json): falló sin llamar al modelo
                tipo, detalle = self.sim_pend
                self.sim_pend = None
                modelo = self._fallo_free(modelo, tipo, detalle)
                if modelo is None:
                    self._final_parcial(t)
                    return "parado"
                antes = self.mandar(modelo)
                estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                continue
            dlg = dialogo_cambio_sesion(t)
            if dlg:  # T17: freebuff pide confirmar el cambio de sesión de modelo
                if consola and (_CLAUDE.search(dlg[0]) or dlg[1] > 0):
                    # nunca Claude ni horas del saldo: se bloquea (Esc, sin confirmar) y cuenta como fallo del modelo
                    self.pt.tecla("esc", 1.0)
                    det = (f"{dlg[0]} takes {dlg[1]} hours from your balance" if dlg[1] else f"{dlg[0]} (Anthropic)")
                    modelo = self._fallo_free(modelo, "claude" if _CLAUDE.search(dlg[0]) else "horas", det)
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
                if dlg[1] == 0:
                    self.progreso(["freebuff pide confirmar el cambio de sesión (0 h): confirmado" if consola
                                   else "[fb] freebuff pide confirmar el cambio de sesión (0 h): confirmado"])
                    self.pt.tecla("enter", 1.5)
                    continue
                aviso = f"freebuff pide gastar {dlg[1]} h para cambiar de modelo: no lo confirmo"
                self.pt.tecla("esc", 1.0)
                self.guardar(aviso=aviso)
                self.progreso([aviso])
                (self.dir / "final.md").write_text(aviso + "\n", encoding="utf-8")
                return "parado"
            nuevo = "\n".join(lineas_nuevas_desde(getattr(self, "base", ""), t))
            if consola:
                cola = self._vigilar_cola(modelo, nuevo)
                if cola == "larga":  # la cola promete más de ESPERA_TOPE_S o dura más de COLA_MAX_S: se cambia de modelo
                    modelo = self._fallo_free(modelo, "cola", "en la cola de freebuff (demasiado larga)")
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
            motivo = rechazo(t)
            if consola and not self.est.get("proxy") and sin_red(nuevo, tarea):
                raise SinRed(AVISO_SIN_RED)
            if consola and not motivo:  # freebuff cae a Claude con un 429 en modo free: se bloquea
                linea = cae_a_claude(nuevo, tarea)
                if linea:
                    self.pt.tecla("esc", 1.0)
                    modelo = self._fallo_free(modelo, "claude", linea)
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
            if not motivo and consola:  # sin cuota (429) o proxy que corta: espera, reintenta y si sigue, el siguiente
                linea = cuota_red(nuevo, tarea, bool(self.est.get("proxy")))
                if linea:
                    tipo = "retirado" if retirado(linea) else "cuota"
                    modelo = self._fallo_free(modelo, tipo, linea)
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
            if motivo:
                if self.est.get("modelo_pedido", "auto") != "auto" and not consola:
                    raise RuntimeError(f"rechazo con «{modelo}»: {motivo}")
                self.est.setdefault("descartados", {})[modelo] = limpiar_motivo(motivo) or "no se puede usar"
                self.progreso([f"{modelo} no se puede usar: pruebo otro modelo gratis" if consola
                               else f"[fb] {modelo} rechazado: {motivo}"])
                for _ in range(3):
                    self.pt.tecla("esc", 1.0)
                    if not rechazo(self.pt.texto()):
                        break
                modelo = self.elegir_consola() if consola else self.elegir(horas)
                self.guardar(modelo=modelo, descartados=self.est["descartados"])
                if consola:
                    self.paso(f"modelo: {modelo}")
                else:
                    self.progreso([f"[fb] modelo: {modelo}"])
                antes = self.enviar(tarea)  # freebuff rechazó el mensaje: no llegó a la conversación
                self.tarea_enviada = True
                estable = 0
                continue
            pol = bloqueo_politica(t, tarea) if ignorar <= 0 else None
            if pol is not None:  # vale con y sin --consola: el mismo mensaje no se reenvía ni se baja de modelo
                aviso = aviso_politica(pol)
                self.guardar(aviso=aviso)
                self.progreso([aviso])
                self._aviso_parado(aviso)
                return "error"
            if consola:
                err = error_modelo(t, tarea) if ignorar <= 0 else None
                ignorar -= 1
                ocioso = ocioso + 1 if err and err.startswith(_SIN_RESPUESTA) else 0
                if err and (no_disponible(err) or retirado(err)) and (no_disponible(_plano(nuevo)) or retirado(_plano(nuevo))):
                    # T16: saturado/devuelto = no disponible; retirado (410) no se espera
                    modelo = self._fallo_free(modelo, "retirado" if retirado(err) else "saturado", err)
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
                if err and (not err.startswith(_SIN_RESPUESTA) or ocioso >= 3):
                    self.progreso([f"{modelo} no dio una respuesta útil: {err}"])
                    if intentos < 2:
                        intentos, ocioso, ignorar = intentos + 1, 0, 1
                        self.progreso(["reintento el mismo mensaje en la misma sesión"])
                        antes = self.enviar(tarea)
                        estable = 0
                        continue
                    # 23-11: tras el reintento, baja al siguiente modelo de 0 h; sin ninguno, SinModelo -> parado
                    modelo = self._fallo_free(modelo, "inutil", err)
                    if modelo is None:
                        self._final_parcial(t)
                        return "parado"
                    antes = self.mandar(modelo)
                    estable, intentos, ocioso, ignorar = 0, 1, 0, 1
                    continue
            self.emitir(t)
            if consola and not self.sim_pend and self.corte_sim():  # F9: tras N pasos reales, todo da cuota simulada
                self.sim_pend = self.corte_sim()
                self.progreso([f"simulado: {modelo} devolvió {self.sim_pend[1].split(' ')[0]}"])
                continue
            por_chat = consola and self.chat_terminado()  # el chat de freebuff dice que acabó: no se espera a la pantalla
            if por_chat or termino(antes, t):
                estable += 1
                if estable >= (1 if por_chat else 2):
                    self.emitir(t, final=True)
                    if consola:
                        self._cerrar_cola(time.time())  # si la cola seguía abierta, su tiempo suma a la espera
                        self.paso("respuesta lista")
                        if self._archivo_simular() is None and getattr(self, "t_envio", None):
                            apuntar_rapidez(modelo, seg=time.time() - self.t_envio)
                        resp, fuera, momento = self.datos_chat()
                        if momento:  # cuándo acabó ESTE trabajo, aunque el chat siga creciendo con los siguientes
                            self.guardar(inicio_respuesta=momento[0], fin_respuesta=momento[1])
                        resp = resp or self.respuesta(t)  # la pantalla solo es el respaldo
                        for c in getattr(self, "cmds_terminal", []):  # lo que hizo en la terminal, como pasos del progreso
                            self.paso(f"terminal {comando_corto(c)}")
                        dudosas = getattr(self, "fuera_dudosas", [])
                        if dudosas and not fuera:
                            aviso = "puede haber escrito fuera de la carpeta: " + "; ".join(dudosas)
                            resp = f"{resp}\n\n{aviso}"
                            self.guardar(aviso=aviso)
                            self.progreso([aviso])
                        if fuera:  # freebuff no limita la escritura a la carpeta: se avisa, no se borra
                            aviso = "escribió fuera de la carpeta: " + ", ".join(fuera)
                            resp = f"{resp}\n\n{aviso}"
                            self.guardar(aviso=aviso, escrituras_fuera=fuera)
                            self.progreso([aviso])
                        (self.dir / "final.md").write_text(resp + "\n", encoding="utf-8")
                    else:
                        (self.dir / "final.md").write_text(respuesta_final(t) + "\n", encoding="utf-8")
                    return "hecho"
            else:
                estable = 0
            if (self.dir / "parar").exists():
                self._final_parcial(t)
                return "parado"
            if time.time() > self.limite:
                self._final_parcial(t)
                return "plazo"

    def _final_parcial(self, t):
        (self.dir / "final.md").write_text("\n".join(lineas_trabajo(t)[-60:]) + "\n", encoding="utf-8")


# --- órdenes

def _nuevo_trabajo(a, cwd, tarea):
    """Crea la carpeta del trabajo y su estado.json. Con --consola / --continuar guarda además esas claves."""
    tid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    d = dir_trabajos() / tid
    d.mkdir(parents=True)
    for nombre in ("progreso.log", "pantalla.txt", "final.md"):
        (d / nombre).write_text("", encoding="utf-8")
    est = {"id": tid, "estado": "trabajando", "fase": "lanzado", "cwd": str(cwd), "tarea": tarea,
           "modelo_pedido": a.modelo, "modelo": None, "descartados": {}, "plazo_min": a.plazo_min,
           "sesion_cerrada": False, "inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
    if getattr(a, "consola", False):
        est["consola"] = True
    if getattr(a, "continuar", None):
        est["continuar"] = a.continuar
    if getattr(a, "proxy", None):
        est["proxy"] = a.proxy
    _escribir_json(d / "estado.json", est)
    return tid, d


def _arrancar_servidor(tid, d, a):
    script = str(Path(__file__).resolve())
    if getattr(a, "consola", False):
        # Sobrevive al cierre de Claude Code (sale de su grupo de procesos); él mismo redirige su salida a servidor.log.
        # (pythonw.exe no vale: sin consola, la ConPTY de pywinpty falla con HRESULT 0x800700BB, medido 26-10)
        _comun().lanzar_sobreviviente([sys.executable, script, "--trabajos", str(dir_trabajos()), "_servir", tid], str(d))
        return
    log = open(d / "servidor.log", "w", encoding="utf-8")
    subprocess.Popen([sys.executable, script, "--trabajos", str(dir_trabajos()), "_servir", tid], cwd=str(d),
                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True,
                     creationflags=FLAGS_SERVIDOR)


def cmd_lanzar(a):
    _deps()  # falla aquí, con mensaje claro, si faltan pywinpty o pyte
    if not (a.archivo or a.texto):
        raise SystemExit("falta --archivo o --texto")
    cwd = Path(a.cwd).resolve()
    if not cwd.is_dir():
        raise SystemExit(f"no existe la carpeta {cwd}")
    if a.archivo:
        ruta = Path(a.archivo).resolve()
        if not ruta.is_file():
            raise SystemExit(f"no existe el archivo {ruta}")
        tarea = _tarea_nueva(a, cwd)
    else:
        tarea = _tarea_nueva(a, cwd)
    tid, d = _nuevo_trabajo(a, cwd, tarea)
    _arrancar_servidor(tid, d, a)
    print(tid)


def _dir_de(tid) -> Path:
    d = dir_trabajos() / tid
    if not (d / "estado.json").is_file():
        raise SystemExit(f"no existe el trabajo {tid}")
    return d


def _vigilar(d: Path, est):
    """Si el servidor ha muerto sin cerrar el estado, lo marca como error."""
    if est.get("estado") in FINALES:
        return est
    pid = est.get("servidor_pid")
    lanzado = time.mktime(time.strptime(est["inicio"], "%Y-%m-%d %H:%M:%S"))
    if (pid and not pid_nuestro(pid, est["inicio"])) or (not pid and time.time() - lanzado > 90):
        time.sleep(1)
        est = _leer_json(d / "estado.json")
        if est.get("estado") not in FINALES:
            # No se mata nada: el PID guardado puede ser ya de otro proceso.
            est.update(estado="error", error=(est.get("error") or "") +
                       " proceso perdido: el servidor murió sin cerrar el trabajo; no se mata ningún PID")
            est["error"] = est["error"].strip()
            _escribir_json(d / "estado.json", est)
    return est


def cmd_esperar(a):
    d = _dir_de(a.id)
    marca = d / "leido"
    desde = int(marca.read_text() or 0) if marca.is_file() else 0
    fin = time.time() + a.max_s

    def soltar():
        nonlocal desde
        with open(d / "progreso.log", "rb") as f:
            f.seek(desde)
            datos = f.read()
        corte = datos.rfind(b"\n") + 1  # solo líneas completas
        if corte:
            sys.stdout.write(datos[:corte].decode("utf-8", "replace").replace("\r\n", "\n"))
            sys.stdout.flush()
            desde += corte
            marca.write_text(str(desde))

    while True:
        est = _vigilar(d, _leer_json(d / "estado.json"))
        soltar()
        if est.get("estado") in FINALES or time.time() >= fin:
            break
        time.sleep(min(SONDEO_S, max(0.1, fin - time.time())))
    estado = est.get("estado", "error")
    print(f"ESTADO: {estado}")
    if estado == "hecho":
        print((d / "final.md").read_text(encoding="utf-8").rstrip())
    elif estado == "error":
        print(est.get("error", ""))


def cmd_parar(a):
    d = _dir_de(a.id)
    (d / "parar").write_text("1")
    fin = time.time() + 90
    est = _leer_json(d / "estado.json")
    inicio = est.get("inicio")
    while (time.time() < fin and est.get("estado") not in FINALES
           and pid_nuestro(est.get("servidor_pid"), inicio)):
        time.sleep(1)
        est = _leer_json(d / "estado.json")
    if est.get("estado") not in FINALES:
        if pid_nuestro(est.get("servidor_pid"), inicio):  # no cerró a tiempo: se cierra a la fuerza
            matar_si_nuestro(est.get("freebuff_pid"), inicio)
            matar_si_nuestro(est.get("servidor_pid"), inicio)
            est.update(estado="parado", fase="fin")
        else:  # sin servidor confirmado: el PID guardado puede ser de otro proceso, no se mata nada
            est.update(estado="error", fase="fin",
                       error="proceso perdido: el servidor ya no existe; no se mata ningún PID")
        _escribir_json(d / "estado.json", est)
    cmd_estado(argparse.Namespace(id=a.id))


def cmd_estado(a):
    if a.id:
        d = _dir_de(a.id)
        est = _vigilar(d, _leer_json(d / "estado.json"))
        corto = {k: est.get(k) for k in ("id", "estado", "fase", "modelo", "descartados", "horas_inicio",
                                         "sesion_cerrada", "error")}
        corto["servidor_vivo"] = pid_nuestro(est.get("servidor_pid"), est.get("inicio"))
        print(json.dumps(corto, ensure_ascii=False))
        return
    trabajos = []
    if dir_trabajos().is_dir():
        for d in sorted(dir_trabajos().iterdir())[-5:]:
            est = _leer_json(d / "estado.json")
            trabajos.append({"id": d.name, "estado": est.get("estado"), "modelo": est.get("modelo")})
    pt = Pantalla(tempfile.mkdtemp(prefix="fb_estado_"))
    try:
        casa = pt.esperar(lambda t: en_casa(t) and horas_restantes(t) is not None, 90)
    finally:
        pt.cerrar()
    horas = horas_restantes(casa) if casa else None
    apuntar_horas(horas)
    print(json.dumps({"horas_restantes": horas, "trabajos": trabajos}, ensure_ascii=False))


def cmd_hacer(a):
    _deps()
    if not (a.archivo or a.texto):
        raise SystemExit("falta --archivo o --texto")
    cwd = Path(a.cwd).resolve()
    if not cwd.is_dir():
        raise SystemExit(f"no existe la carpeta {cwd}")
    if a.archivo:
        ruta = Path(a.archivo).resolve()
        if not ruta.is_file():
            raise SystemExit(f"no existe el archivo {ruta}")
        tarea = _tarea_nueva(a, cwd)
        _asegurar_exclude_free(cwd, str(ruta))
    else:
        tarea = _tarea_nueva(a, cwd)
    tid, d = _nuevo_trabajo(a, cwd, tarea)
    _arrancar_servidor(tid, d, a)
    # esperar como esperar pero con comportamiento especial
    marca = d / "leido"
    desde = int(marca.read_text() or 0) if marca.is_file() else 0
    fin = time.time() + float(getattr(a, "max_s", 540))

    def soltar():
        nonlocal desde
        with open(d / "progreso.log", "rb") as f:
            f.seek(desde)
            datos = f.read()
        corte = datos.rfind(b"\n") + 1
        if corte:
            sys.stdout.write(datos[:corte].decode("utf-8", "replace").replace("\r\n", "\n"))
            sys.stdout.flush()
            desde += corte
            marca.write_text(str(desde))

    while True:
        est = _vigilar(d, _leer_json(d / "estado.json"))
        soltar()
        if est.get("estado") in FINALES or time.time() >= fin:
            break
        time.sleep(min(SONDEO_S, max(0.1, fin - time.time())))
    estado = est.get("estado", "error")
    if estado == "trabajando" and time.time() >= fin:
        print(f"ID: {tid}")
        print("ESTADO: trabajando")
        return
    print(f"ESTADO: {estado}")
    if estado == "hecho":
        print((d / "final.md").read_text(encoding="utf-8").rstrip())
        raiz = _encontrar_raiz_git(cwd)
        if raiz:
            try:
                res = subprocess.run(["git", "status", "--short"], cwd=str(cwd),
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
                if res.returncode == 0:
                    out = res.stdout.decode("utf-8", "replace")
                    lineas = out.splitlines()
                    if lineas:
                        for l in lineas[:30]:
                            print(l)
            except Exception:
                pass
    elif estado == "error":
        print(est.get("error", ""))


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(prog="fb.py", description=__doc__.splitlines()[0])
    p.add_argument("--trabajos", help="carpeta de trabajos (la pasa `lanzar` al servidor; sustituye a FB_TRABAJOS)")
    sub = p.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("lanzar")
    s.add_argument("--cwd", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--archivo")
    g.add_argument("--texto")
    s.add_argument("--modelo", default="auto")
    s.add_argument("--plazo-min", type=float, default=50)
    s.add_argument("--consola", action="store_true", help="modo consola lateral: solo modelos a 0 h, candado de carpeta")
    s.add_argument("--continuar", metavar="ID", help="retoma esa conversación (freebuff --continue ID)")
    s.add_argument("--proxy", help="solo pruebas: HTTPS_PROXY/HTTP_PROXY/ALL_PROXY para el freebuff de este trabajo")
    s = sub.add_parser("hacer")
    s.add_argument("--cwd", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--archivo")
    g.add_argument("--texto")
    s.add_argument("--modelo", default="auto")
    s.add_argument("--plazo-min", type=float, default=50)
    s.add_argument("--consola", action="store_true")
    s.add_argument("--continuar", metavar="ID")
    s.add_argument("--proxy", help="solo pruebas: HTTPS_PROXY/HTTP_PROXY/ALL_PROXY para el freebuff de este trabajo")
    s.add_argument("--max-s", type=float, default=540)
    s = sub.add_parser("esperar")
    s.add_argument("id")
    s.add_argument("--max-s", type=float, default=540)
    s = sub.add_parser("parar")
    s.add_argument("id")
    s = sub.add_parser("estado")
    s.add_argument("id", nargs="?")
    s = sub.add_parser("_servir")
    s.add_argument("id")
    a = p.parse_args(argv)
    if a.trabajos:
        os.environ["FB_TRABAJOS"] = a.trabajos
    if a.orden == "_servir":
        s = Servidor(a.id)
        if s.est.get("consola"):  # lanzado sin redirección (sobreviviente): su salida va a servidor.log
            sys.stdout = sys.stderr = open(s.dir / "servidor.log", "a", encoding="utf-8", buffering=1)
        s.servir()
    else:
        ordenes = {"lanzar": cmd_lanzar, "esperar": cmd_esperar, "parar": cmd_parar, "estado": cmd_estado, "hacer": cmd_hacer}
        ordenes[a.orden](a)


if __name__ == "__main__":
    main()
