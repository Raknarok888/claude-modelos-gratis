#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Router local con la forma de la API de Anthropic, para Claude Code.

Dos modos, que cambian en caliente sin reiniciar Claude Code:
  anthropic  reenvía tal cual a api.anthropic.com con las credenciales que traiga el cliente.
  libre      reparte cada petición a modelos gratis no-Anthropic por niveles, con fallback.

El modo general lo usan las sesiones normales (--hibrido). Una sesión de claude-libre va FIJADA en modo libre
con la cabecera «x-libre-sesion: libre» (o con la credencial «Bearer local»), así nunca depende del modo general
ni lo cambia, y su credencial falsa nunca llega a Anthropic.

Alias de Claude Code en modo libre: opus y fable -> nivel "dificil", sonnet -> "medio",
haiku -> "rapido". Los ids "libre/<nivel>" o "libre/<modelo>" eligen a mano.

Nunca guarda el contenido de los mensajes ni las claves: solo metadatos en peticiones.jsonl.
Solo escucha en 127.0.0.1 y solo atiende a esta máquina (no a páginas web).
"""
from __future__ import annotations

import argparse
import atexit
import http.client
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "0.2.0"
HOME_LIBRE = Path(os.environ.get("MODELOS_LIBRES_HOME") or (Path.home() / ".modelos-libres"))
RUTA_ESTADO = HOME_LIBRE / "estado.json"
RUTA_LOG = HOME_LIBRE / "peticiones.jsonl"
RUTA_PID = HOME_LIBRE / "router.pid"


def _url_anthropic() -> str:
    """Destino del modo anthropic. Solo api.anthropic.com por https, o un servidor local (las pruebas usan uno falso)."""
    u = os.environ.get("MODELOS_LIBRES_ANTHROPIC") or "https://api.anthropic.com"
    p = urlsplit(u)
    if (p.scheme == "https" and p.hostname == "api.anthropic.com") or (
            p.scheme in ("http", "https") and p.hostname in ("127.0.0.1", "localhost")):
        return u.rstrip("/")
    return "https://api.anthropic.com"


ANTHROPIC_URL = _url_anthropic()
# Con lo que contesta una sesión híbrida cuando fallan todos los modelos gratis de un nivel.
MODELO_RESPALDO = "claude-sonnet-5-5"
# Mensajes de Anthropic que significan "no quedan créditos o uso del plan"; un límite por ritmo no cuenta.
AGOTADO = re.compile(r"usage limit|credit balance is too low|limit reached|out of (?:extra )?usage|"
                     r"exceeded your (?:current )?quota|reached your (?:\w+ )?limit", re.I)
# Un 400 que dice que la petición no cabe en el contexto del modelo: no es culpa del modelo y debe llevar a compactar.
CTX_400 = re.compile(r"context (?:length|window)|maximum context|prompt is too long|too many tokens|"
                     r"input (?:is )?too (?:long|large)|reduce the (?:length|size)|exceeds? the (?:model'?s? )?context", re.I)
# Variables de entorno que un catálogo puede usar como clave: solo las que acaban en _API_KEY y no son de Claude/Anthropic.
ENV_CLAVE_OK = re.compile(r"^(?!ANTHROPIC|CLAUDE)[A-Z][A-Z0-9_]*_API_KEY$")

# Cabeceras del cliente que no se copian al destino.
NO_COPIAR = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding",
             "keep-alive", "proxy-connection", "upgrade"}
# Cabeceras del destino que no se devuelven al cliente (la respuesta se cierra al terminar).
NO_DEVOLVER = {"transfer-encoding", "connection", "keep-alive", "content-length",
               "proxy-connection", "upgrade", "server", "date"}
MAX_CUERPO = 64 * 1024 * 1024


def url_destino_ok(url: str) -> bool:
    """Un proveedor del catálogo solo puede ser https, o un servidor de esta máquina."""
    p = urlsplit(url or "")
    return p.scheme == "https" or (p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"))


# --------------------------------------------------------------------------- catálogo
class Catalogo:
    """catalogo.json, recargado solo si cambia en disco."""

    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)
        self.mtime = 0.0
        self.datos: dict = {}
        self.lock = threading.Lock()
        self.recargar()

    def recargar(self) -> None:
        with self.lock:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            self.mtime = self.ruta.stat().st_mtime

    def get(self) -> dict:
        try:
            if self.ruta.stat().st_mtime != self.mtime:
                self.recargar()
        except Exception:
            pass
        return self.datos


# --------------------------------------------------------------------------- claves
_cache_claves: dict[str, tuple[float, str | None]] = {}


def obtener_clave(spec: dict | None) -> str | None:
    """Busca la clave en: variable de entorno (solo *_API_KEY), ~/.modelos-libres/claves.json, auth.json de opencode."""
    if not spec:
        return None
    llave = json.dumps(spec, sort_keys=True)
    ahora = time.time()
    hit = _cache_claves.get(llave)
    if hit and ahora - hit[0] < 30:
        return hit[1]
    clave = None
    env = spec.get("env")
    if env and ENV_CLAVE_OK.match(env) and os.environ.get(env):
        clave = os.environ[env]
    if not clave and spec.get("claves_json"):
        try:
            d = json.loads((HOME_LIBRE / "claves.json").read_text(encoding="utf-8"))
            clave = d.get(spec["claves_json"]) or None
        except Exception:
            pass
    if not clave and spec.get("opencode"):
        try:
            p = Path.home() / ".local" / "share" / "opencode" / "auth.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            clave = (d.get(spec["opencode"]) or {}).get("key") or None
        except Exception:
            pass
    _cache_claves[llave] = (ahora, clave)
    return clave


# --------------------------------------------------------------------------- estado
def _limpiar(texto: str, largo: int = 140) -> str:
    try:
        j = json.loads(texto)
        msg = (j.get("error") or {}).get("message") or j.get("message") or texto
        texto = msg if isinstance(msg, str) else json.dumps(msg)
    except Exception:
        pass
    texto = re.sub(r"[A-Za-z0-9_\-]{24,}", "<x>", texto)
    return " ".join(texto.split())[:largo]


def _segundos(valor) -> float | None:
    try:
        return float(valor)
    except Exception:
        return None


# Cuarentena automática (medido 19-22/10: 9 modelos fallaban >= 80 % y hacían perder 143 min): ventana de 24 h por
# modelo; con >= 8 intentos y >= 80 % de fallos sale 12 h y luego tiene UN intento de prueba (bien: vuelve; mal: otras
# 12 h). Con el log del 22-10 glm53-nvidia (36 %) y nemotron-ultra-nvidia (32 %), que dan 429 sueltos, no caen.
VENTANA_S = 24 * 3600
CUARENTENA_MIN = 8
CUARENTENA_PCT = 0.8
# Estados de «intentos» que no son una llamada al modelo: no cuentan ni a favor ni en contra.
NO_ES_INTENTO = {"contexto", "contexto400", "sin-clave", "sin-proveedor"}
LOG_SEMBRAR = 16 * 1024 * 1024   # lo último del log que se lee al arrancar


def cuarentena_s() -> float:
    try:
        return float(os.environ.get("MODELOS_LIBRES_CUARENTENA_S") or 12 * 3600)
    except ValueError:
        return 12 * 3600.0


def _hhmm(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


class Estado:
    def __init__(self):
        self.lock = threading.RLock()
        self.lock_archivo = threading.Lock()
        self.modo = "anthropic"  # el modo general; las sesiones de claude-libre van fijadas en libre y no lo usan
        self.auto_libre = False
        self.fijados: dict[str, str] = {}
        self.frio: dict[str, dict] = {}
        self.cont: dict[str, dict] = {}
        self.nota = ""
        self.topes: dict[str, int] = {}
        self.ventana: dict[str, list] = {}       # alias -> [(t, ok, causa)] de las últimas 24 h
        self.cuarentena: dict[str, dict] = {}    # alias -> {hasta, motivo, desde}; «probando» solo en memoria
        self.limpio: dict[str, float] = {}       # alias -> desde cuándo cuenta su ventana (tras salir de cuarentena)
        self.cargar()

    def cargar(self) -> None:
        try:
            d = json.loads(RUTA_ESTADO.read_text(encoding="utf-8"))
            self.modo = d.get("modo", self.modo)
            self.auto_libre = bool(d.get("auto_libre", False))
            self.fijados = d.get("fijados", {})
            self.topes = {k: int(v) for k, v in (d.get("topes") or {}).items()}
            self.cuarentena = {k: {"hasta": float(v["hasta"]), "motivo": str(v.get("motivo", "")),
                                   "desde": float(v.get("desde") or 0)}
                               for k, v in (d.get("cuarentena") or {}).items() if isinstance(v, dict) and "hasta" in v}
            self.limpio = {k: float(v) for k, v in (d.get("limpio_desde") or {}).items()}
        except Exception:
            pass

    def guardar(self) -> None:
        with self.lock:
            datos = {"modo": self.modo, "auto_libre": self.auto_libre,
                     "fijados": dict(self.fijados), "topes": dict(self.topes),
                     "cuarentena": {k: {"hasta": v["hasta"], "motivo": v["motivo"], "desde": v.get("desde", 0)}
                                    for k, v in self.cuarentena.items()},
                     "limpio_desde": dict(self.limpio)}
        with self.lock_archivo:
            try:
                HOME_LIBRE.mkdir(parents=True, exist_ok=True)
                RUTA_ESTADO.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception:
                pass

    def aprender_tope(self, alias: str, tope: int) -> None:
        """Recuerda el máximo de tokens de salida que un modelo dijo aceptar, para no repetir el 400."""
        with self.lock:
            self.topes[alias] = tope
        self.guardar()

    def _c(self, alias: str) -> dict:
        return self.cont.setdefault(alias, {"ok": 0, "err": 0, "tokens_in": 0, "tokens_out": 0,
                                            "ms_total": 0, "ultimo_ok": None, "ultimo_error": None})

    def disponible(self, alias: str, ahora: float) -> bool:
        with self.lock:
            f = self.frio.get(alias)
            return not f or f["hasta"] <= ahora

    def frios(self) -> list[tuple[str, dict]]:
        with self.lock:
            return list(self.frio.items())

    # ---- ventana de 24 h, cuarentena y lista negra
    def _anotar(self, alias: str, ok: bool, causa: str, t: float | None = None) -> bool:
        """Apunta un intento en la ventana y decide la cuarentena. Devuelve True si hay que guardar el estado.
        Se llama con self.lock tomado."""
        ahora = time.time() if t is None else t
        v = self.ventana.setdefault(alias, [])
        v.append((ahora, ok, causa))
        corte = ahora - VENTANA_S
        while v and v[0][0] < corte:
            v.pop(0)
        q = self.cuarentena.get(alias)
        if q is not None:
            if not q.get("probando"):
                return False  # una respuesta que ya iba en vuelo al entrar en cuarentena no es la prueba
            if ok:  # la prueba fue bien: vuelve, y su ventana empieza de cero
                self.cuarentena.pop(alias, None)
                self.limpio[alias] = ahora
                self.ventana[alias] = []
            else:   # la prueba falló: otras 12 h
                q.update(hasta=ahora + cuarentena_s(), probando=False)
            return True
        return (not ok) and self._evaluar(alias, ahora)

    def _evaluar(self, alias: str, ahora: float) -> bool:
        v = self.ventana.get(alias) or []
        fallos = [x[2] for x in v if not x[1]]
        if len(v) < CUARENTENA_MIN or len(fallos) < CUARENTENA_PCT * len(v):
            return False
        causa = max(set(fallos), key=fallos.count)
        self.cuarentena[alias] = {"hasta": ahora + cuarentena_s(), "desde": ahora, "probando": False,
                                  "motivo": f"{len(fallos)} de {len(v)} intentos fallaron en 24 h (sobre todo {causa})"}
        return True

    def tasa_fallo(self, alias: str) -> float:
        """Fallos / intentos en la ventana; 0,5 si hay menos de 3 intentos (sin historia no es ni bueno ni malo)."""
        with self.lock:
            v = self.ventana.get(alias) or []
            return sum(1 for x in v if not x[1]) / len(v) if len(v) >= 3 else 0.5

    def vetado(self, alias: str, cat: dict, ahora: float | None = None):
        """(«lista_negra» | «cuarentena», motivo) si el modelo no se debe intentar; None si se puede (una cuarentena
        vencida deja pasar un solo intento de prueba)."""
        ahora = time.time() if ahora is None else ahora
        negro = (cat.get("lista_negra") or {}).get(alias)
        if negro is not None:
            m = negro.get("motivo", "") if isinstance(negro, dict) else str(negro)
            desde = negro.get("desde") if isinstance(negro, dict) else None
            return "lista_negra", f"lista negra: {m}" + (f" (desde {desde})" if desde else "")
        with self.lock:
            q = self.cuarentena.get(alias)
            if q is None:
                return None
            if q["hasta"] > ahora:
                return "cuarentena", f"cuarentena hasta {_hhmm(q['hasta'])}: {q['motivo']}"
            if q.get("probando"):
                return "cuarentena", f"cuarentena vencida, intento de prueba en curso: {q['motivo']}"
        return None

    def reclamar(self, alias: str) -> bool:
        """Justo antes de llamar: si el modelo sale de cuarentena, este es su único intento de prueba."""
        with self.lock:
            q = self.cuarentena.get(alias)
            if q is None:
                return True
            if q["hasta"] > time.time() or q.get("probando"):
                return False
            q["probando"] = True
            return True

    def soltar(self, alias: str) -> None:
        """La prueba no llegó a juzgar al modelo (la petición no cabía): otro intento podrá probarlo."""
        with self.lock:
            q = self.cuarentena.get(alias)
            if q is not None:
                q["probando"] = False

    def sembrar(self, ruta: Path = RUTA_LOG) -> None:
        """Rellena la ventana con la cola del log (solo modo libre, últimas 24 h) y pone en cuarentena a quien toque."""
        try:
            with open(ruta, "rb") as f:
                f.seek(0, 2)
                tam = f.tell()
                f.seek(max(0, tam - LOG_SEMBRAR))
                crudo = f.read()
        except Exception:
            return
        ahora = time.time()
        limite = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ahora - VENTANA_S))
        eventos = []
        for linea in crudo.decode("utf-8", "replace").splitlines():
            if '"libre"' not in linea:
                continue
            try:
                d = json.loads(linea)
                if d.get("modo") != "libre" or str(d.get("t", "")) < limite:
                    continue
                t = time.mktime(time.strptime(d["t"], "%Y-%m-%d %H:%M:%S"))
            except Exception:
                continue
            for it in d.get("intentos") or []:
                if isinstance(it, list) and len(it) >= 2 and it[1] not in NO_ES_INTENTO:
                    eventos.append((t, str(it[0]), False, str(it[1])))
            if d.get("destino"):
                if d.get("status") == 200:
                    eventos.append((t, d["destino"], True, "ok"))
                elif d.get("status") == "cortado":
                    eventos.append((t, d["destino"], False, "cortado"))
        cambio = False
        with self.lock:
            for t, alias, ok, causa in sorted(eventos, key=lambda e: e[0]):
                if t < self.limpio.get(alias, 0):
                    continue
                v = self.ventana.setdefault(alias, [])
                v.append((t, ok, causa))
            for alias in list(self.ventana):
                if alias not in self.cuarentena:
                    cambio = self._evaluar(alias, ahora) or cambio
        if cambio:
            self.guardar()

    def fallo(self, alias: str, status: int, texto: str, retry_after, reset=None, causa: str | None = None) -> None:
        with self.lock:
            guardar = self._anotar(alias, False, causa or (str(status) if status else _limpiar(texto, 40)))
            seg = (self.frio.get(alias) or {}).get("seguidos", 0) + 1
            if status == 429:
                dur = _segundos(retry_after) or min(30 * 2 ** (seg - 1), 900)
                bajo = texto.lower()
                if "per-day" in bajo or "per day" in bajo or "daily" in bajo:
                    # Tope diario (OpenRouter gratis: 50 al día): reintentar cada minuto solo gasta peticiones.
                    dur = max(dur, 3600)
                    r = _segundos(reset)
                    if r:
                        if r > 1e11:  # milisegundos desde 1970
                            restante = r / 1000 - time.time()
                        elif r > 1e9:  # segundos desde 1970
                            restante = r - time.time()
                        else:  # segundos que faltan
                            restante = r
                        dur = max(60.0, min(restante, 86400.0))
            elif status in (401, 402, 403):
                dur = 3600
            elif status in (404, 410):
                dur = 86400
            else:
                dur = min(20 * 2 ** (seg - 1), 600)
            motivo = f"{status} {_limpiar(texto)}"
            self.frio[alias] = {"hasta": time.time() + min(dur, 86400), "motivo": motivo, "seguidos": seg}
            c = self._c(alias)
            c["err"] += 1
            c["ultimo_error"] = motivo
        if guardar:
            self.guardar()

    def ok(self, alias: str, ms: int, tin, tout) -> None:
        with self.lock:
            guardar = self._anotar(alias, True, "ok")
            self.frio.pop(alias, None)
            c = self._c(alias)
            c["ok"] += 1
            c["ms_total"] += ms
            c["tokens_in"] += tin or 0
            c["tokens_out"] += tout or 0
            c["ultimo_ok"] = time.strftime("%H:%M:%S")
        if guardar:
            self.guardar()


CAT: Catalogo
EST = Estado()


RUTA_PCT = Path.home() / ".claude" / "semaforo" / "estado_sesion.json"


def pct_sesion(ruta: Path = RUTA_PCT) -> dict:
    """El % de la ventana de 5 h que la línea de estado deja escrito, con la hora en que lo escribió. Sirve para medir
    cuánto pesa cada tipo de token (router/contexto.py peso); el registro del semáforo dejó de escribirse el 15-10."""
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        cinco = d["rate_limits"]["five_hour"]
        return {"pct5": cinco["used_percentage"], "reset5": cinco["resets_at"], "pct_t": d["escrito_en"]}
    except Exception:
        return {}


def registrar(meta: dict) -> None:
    try:
        HOME_LIBRE.mkdir(parents=True, exist_ok=True)
        meta = dict(meta, t=time.strftime("%Y-%m-%d %H:%M:%S"))
        if meta.get("destino") == "anthropic":
            meta.update(pct_sesion())
        with open(RUTA_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
    except Exception:
        pass


def modo_de_sesion(cab) -> str:
    """El modo que vale para esta petición: «libre» si la sesión va fijada en libre (cabecera x-libre-sesion o la
    credencial falsa «Bearer local»), y si no, el modo general. Una credencial falsa nunca debe llegar a Anthropic."""
    if (cab.get("x-libre-sesion") or "").strip().lower() == "libre":
        return "libre"
    if (cab.get("authorization") or "").strip() == "Bearer local":
        return "libre"
    return EST.modo


# --------------------------------------------------------------------------- orden de los candidatos
try:
    from potencia import NIVEL_CATEGORIA as NIVEL_CATEGORIA_POT   # nivel → categoría de la nota (router/potencia.py)
except Exception:   # sin ese archivo, el mapa por defecto de las listas
    NIVEL_CATEGORIA_POT = {"codigo": "codigo-agentes", "razonar": "razonamiento", "dificil": "razonamiento",
                           "investigar": "contexto-largo", "medio": "conocimiento-general", "rapido": "velocidad"}

RUTA_POTENCIA = Path(__file__).resolve().parent.parent / "listas" / "potencia.json"


class Potencia:
    """listas/potencia.json (lo genera router/potencia.py), recargado solo si cambia en disco.
    Si falta o está roto, datos=None y el router sigue con el orden fiable del catálogo (apuntado en el log una vez)."""

    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)
        self.mtime = -1.0
        self.datos: dict | None = None
        self.aviso = False   # ya se apuntó en el log que no se pudo leer
        self.lock = threading.Lock()
        self.recargar()

    def recargar(self) -> None:
        with self.lock:
            try:
                self.mtime = self.ruta.stat().st_mtime
            except Exception:
                self.mtime = -1.0   # no existe (todavía)
            try:
                d = json.loads(self.ruta.read_text(encoding="utf-8"))
                if not (isinstance(d, dict) and isinstance(d.get("niveles"), dict)):
                    raise ValueError("sin niveles")
                self.datos = d
                self.aviso = False   # volvió a ser legible: el próximo fallo vuelve a apuntarse
            except Exception as e:
                self.datos = None
                if not self.aviso:
                    self.aviso = True
                    registrar({"evento": "orden-fiable",
                               "motivo": _limpiar(f"listas/potencia.json no legible ({type(e).__name__}): "
                                                  "sigo con el orden fiable del catálogo", 160)})

    def get(self) -> dict | None:
        try:
            m = self.ruta.stat().st_mtime
        except Exception:
            m = -1.0
        if m != self.mtime:
            self.recargar()
        return self.datos


POT: Potencia | None = None   # se crea en main() con --potencia (o MODELOS_LIBRES_POTENCIA)


def orden_de_nivel(nivel: str, cat: dict) -> list[str]:
    """Ids del nivel según config.orden: «potencia» usa el orden de listas/potencia.json (sin los ids fb:*, que no son
    una API; los del nivel que no estén en potencia.json van al final en su orden del catálogo), «fiable» (el valor por
    defecto) el orden de niveles del catálogo tal cual. Con potencia.json ausente o roto se sigue en fiable."""
    if POT and str((cat.get("config") or {}).get("orden") or "fiable") == "potencia":
        pot = POT.get()
        if pot:
            ids_cat = list(cat["niveles"].get(nivel, []))
            vistos: set[str] = set()
            cabeza = []
            for a in pot["niveles"].get(nivel) or []:
                if not str(a).startswith("fb:") and a in ids_cat and a not in vistos:
                    vistos.add(a)
                    cabeza.append(a)
            return cabeza + [a for a in ids_cat if a not in vistos]
    return list(cat["niveles"].get(nivel, []))


# --------------------------------------------------------------------------- resolución de modelos
def _cands_nivel(nivel: str, cat: dict) -> list[dict]:
    lista = orden_de_nivel(nivel, cat)
    fij = EST.fijados.get(nivel)
    if fij and fij in cat["modelos"]:
        lista = [fij] + [a for a in lista if a != fij]
    return [dict(cat["modelos"][a], alias=a) for a in lista if a in cat["modelos"]]


def resolver(pedido: str, cat: dict, modo: str):
    """Devuelve ('anthropic', None, None) o ('libre', candidatos, nivel)."""
    bajo = (pedido or "").strip().lower()
    if bajo.startswith("libre/"):
        clave = bajo[len("libre/"):]
        if clave in cat["niveles"]:
            return "libre", _cands_nivel(clave, cat), clave
        if clave in cat["modelos"]:
            return "libre", [dict(cat["modelos"][clave], alias=clave)], None
        return "libre", _cands_nivel("medio", cat), "medio"
    if modo == "anthropic":
        return "anthropic", None, None
    for familia, nivel in cat.get("alias_claude", {}).items():
        if familia in bajo:
            return "libre", _cands_nivel(nivel, cat), nivel
    if bajo in cat["modelos"]:
        return "libre", [dict(cat["modelos"][bajo], alias=bajo)], None
    return "libre", _cands_nivel("medio", cat), "medio"


# Bloques de mensaje que entienden todos los destinos; el resto (configuration_update, server_tool_use...) es de Anthropic.
BLOQUES_OK = {"text", "image", "tool_use", "tool_result", "thinking", "redacted_thinking", "document"}


def limpiar_mensajes(mensajes: list) -> list:
    """Quita los bloques que solo entiende Anthropic y los mensajes que se quedan vacíos.
    Medido: OpenRouter da 400 «Mid-conversation reasoning effort (configuration_update) is not supported»."""
    salida = []
    for m in mensajes:
        cont = m.get("content") if isinstance(m, dict) else None
        if isinstance(cont, list):
            nuevo = [b for b in cont if not isinstance(b, dict) or b.get("type") in BLOQUES_OK]
            if not nuevo:
                continue
            if len(nuevo) != len(cont):
                m = dict(m, content=nuevo)
        salida.append(m)
    return salida


# El bloque «# gitStatus» que Claude Code mete en el contexto (rama, usuario de git, nombres de archivos cambiados) no
# se manda a proveedores de terceros. Medido el 18-10: llega aunque no haya settings ni memoria.
GIT_STATUS = re.compile(r"(?:#\s*gitStatus\s*\n|gitStatus:\s*)This is the git status.*?(?=\n#\s|\n</system-reminder>|\Z)", re.S)
AVISO_GIT = "# gitStatus\n(el router lo quitó: no se envía a modelos de terceros)"


def sin_git(texto: str) -> str:
    return GIT_STATUS.sub(AVISO_GIT, texto) if "gitStatus" in texto else texto


def quitar_git(valor):
    """Quita el bloque de git status de un system o del contenido de un mensaje (texto o lista de bloques)."""
    if isinstance(valor, str):
        return sin_git(valor)
    if isinstance(valor, list):
        return [dict(b, text=sin_git(b["text"])) if isinstance(b, dict) and isinstance(b.get("text"), str) else b
                for b in valor]
    return valor


# Línea 7 del contrato: a un proveedor gratis nunca salen las credenciales de Anthropic, el correo del usuario ni datos de git.
# El bloque «# userEmail» de Claude Code se quita entero; el correo y el usuario sueltos (p. ej. en la memoria) se
# sustituyen; una cadena sk-ant- no se envía nunca.
USER_EMAIL = re.compile(r"(?:#\s*userEmail\s*\n|userEmail:\s*)The user's email address.*?(?=\n#\s|\n</system-reminder>|\Z)", re.S)
AVISO_CORREO = "# datos del usuario\n(el router los quitó: no se envían a modelos de terceros)"
# Términos que nunca salen a un proveedor gratis (tu correo, tu usuario...): variable de entorno
# MODELOS_LIBRES_PRIVADO, separados por comas. El valor por defecto es el de los tests.
_PRIVADO_EXTRA = [t.strip() for t in os.environ.get("MODELOS_LIBRES_PRIVADO",
                  "usuario.prueba@example.com,usuario.prueba").split(",") if t.strip()]
PRIVADO = re.compile("|".join([re.escape(t) for t in _PRIVADO_EXTRA] + [r"sk-ant-[A-Za-z0-9_\-]*"]), re.I)
REDACTADO = "[redactado]"


def redactar_texto(texto: str) -> str:
    if "userEmail" in texto:
        texto = USER_EMAIL.sub(AVISO_CORREO, texto)
    return PRIVADO.sub(REDACTADO, texto)


def redactar(valor, clave=None):
    """Aplica redactar_texto a todas las cadenas de la petición (system, mensajes, resultados de herramientas...).
    Los datos binarios en base64 de imágenes y documentos (source.data) no se tocan."""
    if isinstance(valor, str):
        return valor if clave == "data" else redactar_texto(valor)
    if isinstance(valor, list):
        return [redactar(v) for v in valor]
    if isinstance(valor, dict):
        return {k: redactar(v, k if k == "data" and valor.get("type") in ("base64", "url") else None) for k, v in valor.items()}
    return valor


def tope_en(texto: str) -> int | None:
    """Saca el máximo de tokens de salida de un 400 como «max_tokens (128000) exceeds model's maximum output tokens (65536)»
    (Ollama) o «max_tokens: 128000 > 65536, which is the maximum allowed...» (estilo Anthropic)."""
    t = texto.replace(",", "")
    for patron in (r"maximum (?:output )?tokens?\D{0,20}(\d{3,7})",
                   r"max_tokens:?\s*\d+\s*>\s*(\d{3,7})",
                   r"max_tokens\D{0,60}(?:<=|at most|maximum of|limit of|no more than)\D{0,5}(\d{3,7})",
                   r"less than or equal to\D{0,5}(\d{3,7})",
                   r"(?:output )?token limit\D{0,20}(\d{3,7})"):
        m = re.search(patron, t, re.I)
        if m:
            return int(m.group(1))
    return None


def estimar_tokens(cuerpo: dict) -> int:
    """Estimación barata de los tokens de entrada: caracteres / 3,5. Las imágenes y documentos en base64 no cuentan
    como texto (serían cientos de miles de tokens falsos): se cuentan como unos 1.600 tokens fijos cada uno."""
    quitar = 0
    extra = 0
    for m in cuerpo.get("messages") or []:
        cont = m.get("content") if isinstance(m, dict) else None
        if isinstance(cont, list):
            for b in cont:
                if isinstance(b, dict) and b.get("type") in ("image", "document"):
                    src = b.get("source")
                    dato = src.get("data") if isinstance(src, dict) else None
                    if isinstance(dato, str):
                        quitar += len(dato)
                        extra += 1600
    return max(1, int((len(json.dumps(cuerpo, ensure_ascii=False)) - quitar) / 3.5) + extra)


def podar(herramientas: list) -> list:
    """Las herramientas que un gratis no puede usar: las diferidas, las MCP y ToolSearch."""
    return [t for t in herramientas if not (
        t.get("defer_loading") or str(t.get("name", "")).startswith("mcp__") or t.get("name") == "ToolSearch")]


def estimar_para(cuerpo: dict, prov: dict) -> int:
    """Los tokens que de verdad recibe este proveedor. Medido el 19-10: contar las herramientas MCP que adaptar quita
    daba 172k de mediana frente a 41k reales, y dejaba ~4k de salida a un constructor en GLM-5.3."""
    if prov.get("podar_herramientas", True) and isinstance(cuerpo.get("tools"), list):
        return estimar_tokens(dict(cuerpo, tools=podar(cuerpo["tools"])))
    return estimar_tokens(cuerpo)


def adaptar(cuerpo: dict, cand: dict, prov: dict) -> dict:
    """Prepara la petición para un destino que no es Anthropic."""
    c = dict(cuerpo)
    c["model"] = cand["id"]
    for k in prov.get("quitar_claves", ["context_management"]):
        c.pop(k, None)
    if "thinking" in c and cand.get("razona") is False:
        c.pop("thinking", None)
    topes = [t for t in (cand.get("max_salida"), EST.topes.get(cand.get("alias", ""))) if t]
    tope = min(topes) if topes else None
    if "system" in c:
        c["system"] = quitar_git(c["system"])
    if isinstance(c.get("messages"), list):
        c["messages"] = [dict(m, content=quitar_git(m.get("content"))) if isinstance(m, dict) else m
                         for m in limpiar_mensajes(c["messages"])]
    if tope and isinstance(c.get("max_tokens"), int) and c["max_tokens"] > tope:
        c["max_tokens"] = tope
    if prov.get("podar_herramientas", True) and isinstance(c.get("tools"), list):
        c["tools"] = podar(c["tools"])
        if not c["tools"]:
            c.pop("tools", None)
            c.pop("tool_choice", None)
    c = redactar(c)
    return a_openai(c, prov) if prov.get("formato") == "openai" else c


# --------------------------------------------------------------------------- proveedores con formato OpenAI
def _texto_de(valor) -> str:
    """Junta los textos de un contenido de Anthropic (cadena, o lista de bloques: solo los de tipo text)."""
    if isinstance(valor, str):
        return valor
    if isinstance(valor, list):
        return "\n".join(b["text"] if isinstance(b, dict) else b for b in valor
                         if (isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) and b["text"])
                         or (isinstance(b, str) and b))
    return ""


# Gemini 3 exige que cada llamada a herramienta vuelva con la firma que trajo (400 «missing a thought_signature» si no;
# medido el 19-10). Se recuerda por id de llamada; si el router se reinició y no la recuerda, va el comodín que documenta
# Google («skip_thought_signature_validator»), también medido el 19-10.
FIRMAS: dict[str, dict] = {}
FIRMA_COMODIN = {"google": {"thought_signature": "skip_thought_signature_validator"}}


def a_openai(c: dict, prov: dict | None = None) -> dict:
    """Petición de Anthropic (ya limpia y redactada) -> /v1/chat/completions de OpenAI. Siempre sin streaming.
    Los bloques thinking e image y los campos que OpenAI no conoce se dejan fuera."""
    msgs: list[dict] = []
    sistema = _texto_de(c.get("system"))
    if sistema:
        msgs.append({"role": "system", "content": sistema})
    for m in c.get("messages") or []:
        if not isinstance(m, dict):
            continue
        rol, cont = m.get("role"), m.get("content")
        # Claude Code mete avisos con rol system a mitad de conversación; los modelos con plantilla tipo Qwen solo
        # admiten system al principio (OVH devuelve 400 «System message must be at the beginning»): van como user.
        if rol != "assistant":
            rol = "user"
        if isinstance(cont, str):
            if cont:
                msgs.append({"role": rol, "content": cont})
            continue
        if not isinstance(cont, list):
            continue
        textos: list[str] = []
        llamadas: list[dict] = []
        resultados: list[dict] = []
        for b in cont:
            if not isinstance(b, dict):
                continue
            tipo = b.get("type")
            if tipo == "text" and isinstance(b.get("text"), str) and b["text"]:
                textos.append(b["text"])
            elif tipo == "tool_use":
                entrada = b.get("input") if isinstance(b.get("input"), dict) else {}
                llamada = {"id": b.get("id", ""), "type": "function",
                           "function": {"name": b.get("name", ""), "arguments": json.dumps(entrada, ensure_ascii=False)}}
                if (prov or {}).get("firma") == "gemini":
                    llamada["extra_content"] = FIRMAS.get(llamada["id"], FIRMA_COMODIN)
                llamadas.append(llamada)
            elif tipo == "tool_result":
                resultados.append({"role": "tool", "tool_call_id": b.get("tool_use_id", ""),
                                   "content": _texto_de(b.get("content"))})
        if rol == "assistant":
            if textos or llamadas:
                msg = {"role": "assistant", "content": "\n".join(textos) if textos else None}
                if llamadas:
                    msg["tool_calls"] = llamadas
                msgs.append(msg)
        else:
            msgs.extend(resultados)  # los resultados van pegados a las llamadas del mensaje anterior
            if textos:
                msgs.append({"role": rol or "user", "content": "\n".join(textos)})
    o: dict = {"model": c.get("model"), "messages": msgs, "stream": False}
    for k in ("max_tokens", "temperature", "top_p"):
        if isinstance(c.get(k), (int, float)) and not isinstance(c.get(k), bool):
            o[k] = c[k]
    if isinstance(c.get("stop_sequences"), list) and c["stop_sequences"]:
        o["stop"] = c["stop_sequences"]
    herramientas = []
    for t in c.get("tools") or []:
        if isinstance(t, dict) and t.get("name"):
            f = {"name": t["name"], "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}
            if t.get("description"):
                f["description"] = t["description"]
            herramientas.append({"type": "function", "function": f})
    if herramientas:
        o["tools"] = herramientas
        tc = c.get("tool_choice")
        if isinstance(tc, dict):
            if tc.get("type") == "auto":
                o["tool_choice"] = "auto"
            elif tc.get("type") == "any":
                o["tool_choice"] = "required"
            elif tc.get("type") == "none":
                o["tool_choice"] = "none"
            elif tc.get("type") == "tool" and tc.get("name"):
                o["tool_choice"] = {"type": "function", "function": {"name": tc["name"]}}
    return o


def openai_a_anthropic(bruto: bytes, cand: dict) -> dict | None:
    """Respuesta de /v1/chat/completions -> mensaje de Anthropic. None si no es una respuesta de modelo."""
    try:
        j = json.loads(bruto)
        msg = j["choices"][0]["message"]
        assert isinstance(msg, dict)
    except Exception:
        return None
    contenido: list[dict] = []
    texto = _texto_de(msg.get("content"))
    if texto:
        contenido.append({"type": "text", "text": texto})
    llamadas = msg.get("tool_calls") if isinstance(msg.get("tool_calls"), list) else []
    for i, tc in enumerate(llamadas):
        f = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
        args = f.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        ident = tc.get("id") or f"toolu_{i}"
        if isinstance(tc, dict) and isinstance(tc.get("extra_content"), dict):
            if len(FIRMAS) > 5000:
                FIRMAS.clear()
            FIRMAS[ident] = tc["extra_content"]
        contenido.append({"type": "tool_use", "id": ident, "name": f.get("name", ""),
                          "input": args if isinstance(args, dict) else {}})
    fin = j["choices"][0].get("finish_reason")
    if fin == "tool_calls" or (llamadas and fin in (None, "stop")):
        parada = "tool_use"
    elif fin == "length":
        parada = "max_tokens"
    else:
        parada = "end_turn"
    uso = j.get("usage") if isinstance(j.get("usage"), dict) else {}
    return {"id": j.get("id") or "msg_libre", "type": "message", "role": "assistant",
            "model": j.get("model") or cand.get("id"), "content": contenido, "stop_reason": parada, "stop_sequence": None,
            "usage": {"input_tokens": int(uso.get("prompt_tokens") or 0), "output_tokens": int(uso.get("completion_tokens") or 0)}}


def sse_de_mensaje(msg: dict) -> bytes:
    """El SSE de Anthropic de un mensaje ya completo: un bloque tras otro, con su contenido entero en un solo delta."""
    def ev(nombre: str, datos: dict) -> bytes:
        return f"event: {nombre}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n".encode("utf-8")

    uso = msg.get("usage") or {}
    salida = [ev("message_start", {"type": "message_start", "message": dict(
        msg, content=[], stop_reason=None, usage={"input_tokens": uso.get("input_tokens", 0), "output_tokens": 0})})]
    for i, b in enumerate(msg.get("content") or []):
        if b["type"] == "text":
            salida.append(ev("content_block_start", {"type": "content_block_start", "index": i,
                                                     "content_block": {"type": "text", "text": ""}}))
            salida.append(ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                                     "delta": {"type": "text_delta", "text": b["text"]}}))
        else:
            salida.append(ev("content_block_start", {"type": "content_block_start", "index": i, "content_block": {
                "type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}}))
            salida.append(ev("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {
                "type": "input_json_delta", "partial_json": json.dumps(b["input"], ensure_ascii=False)}}))
        salida.append(ev("content_block_stop", {"type": "content_block_stop", "index": i}))
    salida.append(ev("message_delta", {"type": "message_delta",
                                       "delta": {"stop_reason": msg.get("stop_reason"), "stop_sequence": None},
                                       "usage": {"output_tokens": uso.get("output_tokens", 0)}}))
    salida.append(ev("message_stop", {"type": "message_stop"}))
    return b"".join(salida)


def cabeceras_destino(prov: dict, clave: str) -> dict:
    cab = {
        "Content-Type": "application/json",
        "Accept-Encoding": "identity",
        "User-Agent": prov.get("user_agent", "modelos-libres/" + VERSION),
    }
    if prov.get("formato") != "openai":
        cab["anthropic-version"] = "2023-06-01"
    auth = prov.get("auth", "bearer")
    if "bearer" in auth:
        cab["Authorization"] = "Bearer " + clave
    if "xapikey" in auth:
        cab["x-api-key"] = clave
    cab.update(prov.get("cabeceras_extra", {}))
    return cab


def plazos(cfg: dict, entorno=None) -> tuple[float, float]:
    """(primer byte, lectura entre trozos) en segundos. Un proveedor que no manda nada en «primer_byte_s» (90 s) se
    abandona; una vez que habla, cada trozo tiene «timeout_s» (300 s), así un stream largo que va soltando no se corta.
    Medido 19-22/10: 73 intentos colgados hasta 300 s (glm53-nvidia 58, deepseek-v41-flash-nvidia 15). Las variables
    MODELOS_LIBRES_PRIMER_BYTE_S y MODELOS_LIBRES_LECTURA_S mandan sobre la config (las usan las pruebas)."""
    entorno = os.environ if entorno is None else entorno

    def num(clave_env: str, valor, defecto: float) -> float:
        for v in (entorno.get(clave_env), valor):
            try:
                if v not in (None, ""):
                    return float(v)
            except (TypeError, ValueError):
                pass
        return defecto
    return (num("MODELOS_LIBRES_PRIMER_BYTE_S", cfg.get("primer_byte_s"), 90.0),
            num("MODELOS_LIBRES_LECTURA_S", cfg.get("timeout_s"), 300.0))


def poner_plazo(conn, seg: float) -> None:
    """Cambia el plazo de lectura de una conexión ya abierta (de primer byte a lectura entre trozos)."""
    try:
        if conn.sock is not None:
            conn.sock.settimeout(seg)
    except Exception:
        pass


def abrir(url: str, cab: dict, datos: bytes | None, timeout: float, metodo: str = "POST"):
    u = urlsplit(url)
    clase = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    conn = clase(u.hostname, u.port, timeout=timeout)
    ruta = u.path + (("?" + u.query) if u.query else "")
    conn.request(metodo, ruta, body=datos, headers=cab)
    return conn, conn.getresponse()


def sacar_tokens(cabeza: bytes, cola: bytes):
    h = cabeza.decode("utf-8", "replace")
    c = cola.decode("utf-8", "replace")
    ent = re.findall(r'"input_tokens"\s*:\s*(\d+)', h) or re.findall(r'"input_tokens"\s*:\s*(\d+)', c)
    sal = re.findall(r'"output_tokens"\s*:\s*(\d+)', c)
    return (int(ent[0]) if ent else None), (int(sal[-1]) if sal else None)


def sacar_cache(cabeza: bytes, cola: bytes):
    """Tokens leídos de la caché y escritos en ella, del message_start de Anthropic. Son la mayor parte del coste del
    hilo y input_tokens no los cuenta (sale 2 con 170k en caché)."""
    texto = cabeza.decode("utf-8", "replace") + cola.decode("utf-8", "replace")
    lee = re.findall(r'"cache_read_input_tokens"\s*:\s*(\d+)', texto)
    escribe = re.findall(r'"cache_creation_input_tokens"\s*:\s*(\d+)', texto)
    return (int(lee[0]) if lee else None), (int(escribe[0]) if escribe else None)


def estimar_visible(cuerpo: dict) -> int:
    """Lo que Anthropic mete en el contexto: las herramientas diferidas (búsqueda de herramientas) no cuentan."""
    if isinstance(cuerpo.get("tools"), list):
        return estimar_tokens(dict(cuerpo, tools=[t for t in cuerpo["tools"] if not t.get("defer_loading")]))
    return estimar_tokens(cuerpo)


def reparto(cuerpo: dict) -> dict:
    """De qué está hecho el contexto, en tokens estimados (caracteres / 3,5): sistema, mensajes, herramientas propias y
    herramientas MCP por servidor. Las diferidas no entran en el contexto: se cuentan aparte. Medido el 19-10: la
    primera petición de una sesión escribió 258.573 tokens en caché con 279 herramientas y 0 diferidas."""
    def tok(x) -> int:
        return int(len(json.dumps(x, ensure_ascii=False)) / 3.5)
    r = {"sistema": tok(cuerpo.get("system", "")), "mensajes": 0, "herr_propias": 0, "herr_mcp": {},
         "n_diferidas": 0, "est_diferidas": 0}
    if isinstance(cuerpo.get("messages"), list):
        r["mensajes"] = tok(cuerpo["messages"])
        r["n_mensajes"] = len(cuerpo["messages"])  # 1 = primera petición de una sesión
    for t in cuerpo.get("tools") or []:
        if not isinstance(t, dict):
            continue
        nombre = str(t.get("name", ""))
        if t.get("defer_loading"):
            r["n_diferidas"] += 1
            r["est_diferidas"] += tok(t)
        elif nombre.startswith("mcp__"):
            servidor = nombre.split("__")[1]
            r["herr_mcp"][servidor] = r["herr_mcp"].get(servidor, 0) + tok(t)
        else:
            r["herr_propias"] += tok(t)
    return r


def es_respuesta_modelo(cuerpo: bytes) -> bool:
    """Un mensaje de la API de Anthropic: un objeto JSON con la lista «content» (y no de tipo error)."""
    try:
        j = json.loads(cuerpo)
    except Exception:
        return False
    return isinstance(j, dict) and j.get("type") != "error" and isinstance(j.get("content"), list)


INICIO_SSE = (b"event:", b"data:", b":")


def leer_inicio(resp, minimo: int = 8) -> bytes:
    """Lee (y consume) los primeros bytes del cuerpo, ya sin el chunked, para decidir si es un stream de eventos. Quien
    llama tiene que devolverlos al cliente."""
    ini = b""
    leer = getattr(resp, "read1", None) or (lambda n: resp.read(n))
    while len(ini) < minimo:
        try:
            trozo = leer(16384)
        except TimeoutError:
            if not ini:
                raise  # ni un byte en el plazo de primer byte: quien llama lo trata como colgado
            break
        except Exception:
            break
        if not trozo:
            break
        ini += trozo
    return ini


# --------------------------------------------------------------------------- cuotas
_cuota_cache: dict = {"t": 0.0, "v": None, "trabajando": False}


def _refrescar_cuotas(cat: dict) -> None:
    v = None
    try:
        prov = cat.get("proveedores", {}).get("openrouter")
        clave = obtener_clave(prov.get("clave")) if prov else None
        if clave and prov.get("url", "").startswith("https://openrouter.ai/"):
            conn, resp = abrir("https://openrouter.ai/api/v1/key",
                               {"Authorization": "Bearer " + clave, "Accept-Encoding": "identity"}, None, 6, "GET")
            d = json.loads(resp.read()).get("data", {})
            conn.close()
            if d.get("free_model_daily_requests"):
                v = {"openrouter": {"gratis_dia": d.get("free_model_daily_requests"), "es_gratuita": d.get("is_free_tier")}}
            else:  # respuesta sin el dato (error, cambio de formato): se queda el último dato bueno
                v = _cuota_cache["v"]
    except Exception:
        v = _cuota_cache["v"]  # si falla la red se queda el último dato bueno, en vez de desaparecer del panel
    _cuota_cache["v"] = v
    _cuota_cache["t"] = time.time()
    _cuota_cache["trabajando"] = False


def cuotas(cat: dict):
    """Cuota gratis que le queda al usuario en OpenRouter (GET /api/v1/key, sin mostrar la clave). Se refresca en un hilo
    aparte cada 60 s y aquí solo se lee la caché: /_libre/estado nunca espera a la red."""
    if time.time() - _cuota_cache["t"] >= 60 and not _cuota_cache["trabajando"]:
        _cuota_cache["trabajando"] = True
        threading.Thread(target=_refrescar_cuotas, args=(cat,), daemon=True).start()
    return _cuota_cache["v"]


# --------------------------------------------------------------------------- página de estado
# La página del panel web vive en router/panel.html.
PAGINA = (Path(__file__).resolve().parent / "panel.html").read_text(encoding="utf-8")

# La página no se puede enmarcar en otra web y solo habla con su propio router.
CABECERAS_PAGINA = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "connect-src 'self'; frame-ancestors 'none'",
}


# --------------------------------------------------------------------------- servidor
class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "modelos-libres/" + VERSION

    def log_message(self, *a):  # silencio: nada de contenido en consola
        pass

    # ---- respuestas
    def json_resp(self, codigo: int, obj, extra: dict | None = None) -> None:
        cuerpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        for k, v in (extra or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(cuerpo)

    def error_anthropic(self, codigo: int, tipo: str, mensaje: str, extra: dict | None = None) -> None:
        self.json_resp(codigo, {"type": "error", "error": {"type": tipo, "message": mensaje}}, extra)

    def reenviar(self, resp, extra: dict, previo: bytes = b""):
        """Pasa la respuesta del destino al cliente trozo a trozo.
        Devuelve (bytes, cabeza, cola, cortado). cortado = el destino cerró a medias (excepción al leer, o un SSE sin
        message_stop); un cliente que se va no cuenta."""
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in NO_DEVOLVER:
                self.send_header(k, v)
        for k, v in extra.items():
            self.send_header(k, str(v))
        self.end_headers()
        cabeza = b""
        cola = b""
        total = 0
        cortado = False
        cliente_se_fue = False
        self.sg_visto = False  # la revisión del modo auto en el servidor devuelve safeguard_results en la respuesta
        leer = getattr(resp, "read1", None) or (lambda n: resp.read(n))
        while True:
            if previo:  # primeros bytes que ya se leyeron para validar el stream
                trozo, previo = previo, b""
            else:
                try:
                    trozo = leer(16384)
                except Exception:
                    cortado = True
                    break
            if not trozo:
                break
            total += len(trozo)
            if not self.sg_visto and b"safeguard" in trozo:
                self.sg_visto = True
            if len(cabeza) < 4096:
                cabeza = (cabeza + trozo)[:4096]
            cola = (cola + trozo)[-4096:]
            try:
                self.wfile.write(trozo)
                self.wfile.flush()
            except Exception:
                cliente_se_fue = True
                break
        if (not cortado and not cliente_se_fue and "text/event-stream" in (resp.getheader("Content-Type") or "")
                and b"message_stop" not in cola):
            cortado = True
        return total, cabeza, cola, cortado

    def devolver_cuerpo(self, resp, cuerpo: bytes, extra: dict):
        """Como reenviar, para un cuerpo que ya se leyó entero (se validó antes de enviarlo)."""
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in NO_DEVOLVER:
                self.send_header(k, v)
        for k, v in extra.items():
            self.send_header(k, str(v))
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
            self.wfile.flush()
        except Exception:
            pass
        return len(cuerpo), cuerpo[:4096], cuerpo[-4096:], False

    def devolver_sintetico(self, cuerpo: bytes, tipo: str, extra: dict):
        """Envía una respuesta construida por el router (la traducción de un proveedor OpenAI); mismas cuentas que reenviar."""
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        for k, v in extra.items():
            self.send_header(k, str(v))
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
            self.wfile.flush()
        except Exception:
            pass
        return len(cuerpo), cuerpo[:4096], cuerpo[-4096:], False

    def origen_ok(self) -> bool:
        """Solo atiende a quien habla desde esta máquina y no desde una página web. Comprueba el Host (contra el
        rebind de DNS), el Origin y Sec-Fetch-Site (un navegador los manda en cualquier POST entre sitios;
        Claude Code, que es Node, no manda Origin)."""
        puerto = self.server.server_address[1]
        host = (self.headers.get("Host") or "").lower()
        if host not in (f"127.0.0.1:{puerto}", f"localhost:{puerto}", "127.0.0.1", "localhost"):
            return False
        origen = self.headers.get("Origin")
        if origen and origen not in (f"http://127.0.0.1:{puerto}", f"http://localhost:{puerto}"):
            return False
        return self.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site")

    # ---- GET
    def do_GET(self):
        if not self.origen_ok():
            return self.error_anthropic(403, "permission_error", "El router solo atiende a esta máquina, no a páginas web.")
        ruta = self.path.split("?")[0]
        cat = CAT.get()
        modo = modo_de_sesion(self.headers)
        if ruta in ("/", "/_libre/salud"):
            return self.json_resp(200, {"ok": True, "app": "modelos-libres", "modo": EST.modo, "version": VERSION})
        if ruta in ("/_libre", "/_libre/"):
            cuerpo = PAGINA.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            for k, v in CABECERAS_PAGINA.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        if ruta == "/_libre/estado":
            return self.json_resp(200, self.estado_json(cat))
        if ruta.startswith("/v1/models") and modo == "libre":
            datos = [{"type": "model", "id": "libre/" + n, "display_name": "libre/" + n} for n in list(cat["niveles"]) + list(cat["modelos"])]
            return self.json_resp(200, {"data": datos, "has_more": False, "first_id": None, "last_id": None})
        if modo == "anthropic":
            return self.pasar_anthropic(None, "", time.time())
        return self.error_anthropic(404, "not_found_error", "ruta desconocida en el router")

    def estado_json(self, cat: dict) -> dict:
        ahora = time.time()
        niveles = {}
        for nivel in cat["niveles"]:
            filas = []
            for c in _cands_nivel(nivel, cat):
                a = c["alias"]
                with EST.lock:
                    f = dict(EST.frio.get(a) or {}) or None
                    k = dict(EST.cont.get(a) or {})
                prov = cat["proveedores"].get(c["proveedor"], {})
                v = EST.vetado(a, cat, ahora)
                with EST.lock:
                    q = dict(EST.cuarentena.get(a) or {}) or None
                    vent = list(EST.ventana.get(a) or [])
                filas.append({
                    "alias": a, "id": c["id"], "proveedor": c["proveedor"], "ctx": c.get("ctx"),
                    "fijado": EST.fijados.get(nivel) == a, "clave": prov.get("auth") == "ninguna" or bool(obtener_clave(prov.get("clave"))),
                    "enfriado": bool(f and f["hasta"] > ahora), "motivo": f["motivo"] if f and f["hasta"] > ahora else None,
                    "reintento_en": max(0, int(f["hasta"] - ahora)) if f else 0,
                    "ok": k.get("ok", 0), "err": k.get("err", 0),
                    "tokens_in": k.get("tokens_in", 0), "tokens_out": k.get("tokens_out", 0),
                    "ultimo_ok": k.get("ultimo_ok"), "ultimo_error": k.get("ultimo_error"),
                    # lista negra manual o cuarentena automática: cuentan como enfriado para quien solo mira eso
                    "vetado": v[0] if v else None, "vetado_motivo": v[1] if v else None,
                    "cuarentena_hasta": _hhmm(q["hasta"]) if q else None,
                    "ventana_24h": {"intentos": len(vent), "fallos": sum(1 for x in vent if not x[1])},
                })
                if v:
                    filas[-1].update(enfriado=True, motivo=v[1])
            niveles[nivel] = filas
        with EST.lock:
            cuar = {a: {"hasta": _hhmm(q["hasta"]), "hasta_ts": q["hasta"], "motivo": q["motivo"],
                        "prueba_pendiente": q["hasta"] <= ahora} for a, q in EST.cuarentena.items()}
        # Cadena del nivel según el modo de orden vigente (para que el mod la lea): la lista viva ya ordenada,
        # con la nota de potencia.json en la categoría del nivel y el estado de cada modelo.
        pot = POT.get() if POT and str((cat.get("config") or {}).get("orden") or "fiable") == "potencia" else None
        cadena: dict[str, list] = {}
        for nivel in cat["niveles"]:
            filas_cad = []
            for c in _cands_nivel(nivel, cat):
                a = c["alias"]
                with EST.lock:
                    f = dict(EST.frio.get(a) or {}) or None
                v = EST.vetado(a, cat, ahora)
                if v:
                    est_cad = "vetado" if v[0] == "lista_negra" else "cuarentena"
                elif f and f["hasta"] > ahora:
                    est_cad = "enfriado"
                else:
                    est_cad = "listo"
                notas = ((pot or {}).get("modelos") or {}).get(a, {}).get("notas") or {}
                filas_cad.append({"id": a, "nota": notas.get(NIVEL_CATEGORIA_POT.get(nivel, "")), "estado": est_cad})
            cadena[nivel] = filas_cad
        return {"modo": EST.modo, "auto_libre": EST.auto_libre, "fijados": dict(EST.fijados), "nota": EST.nota,
                "lista_negra": cat.get("lista_negra") or {}, "cuarentena": cuar,
                "pid": os.getpid(), "alias_claude": cat.get("alias_claude", {}), "niveles": niveles,
                "orden": "potencia" if pot else "fiable", "cadena": cadena,
                "cuotas": cuotas(cat), "version": VERSION}

    # ---- POST
    def do_POST(self):
        if not self.origen_ok():
            return self.error_anthropic(403, "permission_error", "El router solo atiende a esta máquina, no a páginas web.")
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.error_anthropic(400, "invalid_request_error", "Content-Length no válido")
        if largo < 0 or largo > MAX_CUERPO:
            return self.error_anthropic(400, "invalid_request_error", "Content-Length fuera de rango")
        crudo = self.rfile.read(largo) if largo else b""
        ruta = self.path.split("?")[0]
        cat = CAT.get()
        modo = modo_de_sesion(self.headers)
        if ruta.startswith("/_libre/"):
            return self.admin(ruta, crudo, cat)
        if ruta.endswith("/messages/count_tokens"):
            try:
                cuerpo = json.loads(crudo)
                pedido = cuerpo.get("model", "") if isinstance(cuerpo, dict) else ""
            except Exception:
                cuerpo, pedido = None, ""
            if resolver(pedido, cat, modo)[0] == "anthropic":
                return self.pasar_anthropic(crudo, pedido, time.time())
            tokens = estimar_tokens(cuerpo) if isinstance(cuerpo, dict) else int(len(crudo) / 3.5)
            return self.json_resp(200, {"input_tokens": tokens})
        if ruta.endswith("/messages"):
            return self.mensajes(crudo, cat, modo)
        if modo == "anthropic":
            return self.pasar_anthropic(crudo, "", time.time())
        return self.error_anthropic(404, "not_found_error", "ruta desconocida en el router")

    def admin(self, ruta: str, crudo: bytes, cat: dict):
        try:
            d = json.loads(crudo or b"{}")
        except Exception:
            return self.json_resp(400, {"error": "json no valido"})
        if not isinstance(d, dict):
            return self.json_resp(400, {"error": "se esperaba un objeto JSON"})
        if ruta == "/_libre/modo":
            if d.get("modo") not in ("libre", "anthropic"):
                return self.json_resp(400, {"error": "modo debe ser libre o anthropic"})
            with EST.lock:
                EST.modo = d["modo"]
            EST.guardar()
        elif ruta == "/_libre/fijar":
            nivel, modelo = d.get("nivel"), d.get("modelo")
            if nivel not in cat["niveles"]:
                return self.json_resp(400, {"error": "nivel desconocido"})
            if modelo is not None and modelo not in cat["modelos"]:
                return self.json_resp(400, {"error": "modelo desconocido"})
            with EST.lock:
                if modelo is None:
                    EST.fijados.pop(nivel, None)
                else:
                    EST.fijados[nivel] = modelo
            EST.guardar()
        elif ruta == "/_libre/auto":
            with EST.lock:
                EST.auto_libre = bool(d.get("auto"))
            EST.guardar()
        elif ruta == "/_libre/limpiar":
            with EST.lock:
                EST.frio.clear()
        elif ruta == "/_libre/recargar":
            CAT.recargar()
        else:
            return self.json_resp(404, {"error": "ruta de administración desconocida"})
        return self.json_resp(200, {"ok": True, "modo": EST.modo, "fijados": dict(EST.fijados)})

    # ---- /v1/messages
    def mensajes(self, crudo: bytes, cat: dict, modo: str):
        t0 = time.time()
        try:
            cuerpo = json.loads(crudo)
            if not isinstance(cuerpo, dict):
                raise ValueError
        except Exception:
            if modo == "anthropic":
                return self.pasar_anthropic(crudo, "", t0)
            return self.error_anthropic(400, "invalid_request_error", "cuerpo JSON no válido")
        pedido = cuerpo.get("model", "")
        destino, cands, nivel = resolver(pedido, cat, modo)
        if destino == "anthropic":
            return self.pasar_anthropic(crudo, pedido, t0)
        return self.servir_libre(cuerpo, pedido, cands or [], nivel, cat, t0)

    def llamar_candidato(self, cuerpo, c, prov, clave, timeout):
        """Una llamada al destino. Si responde 400 porque max_tokens supera su tope, aprende el tope y repite una vez.
        Devuelve (conexión, respuesta, texto ya leído del error o None)."""
        for vuelta in range(2):
            datos = json.dumps(adaptar(cuerpo, c, prov), ensure_ascii=False).encode("utf-8")
            conn, resp = abrir(prov["url"], cabeceras_destino(prov, clave), datos, timeout)
            if resp.status != 400 or vuelta == 1:
                return conn, resp, None
            texto = resp.read(4096).decode("utf-8", "replace")
            n = tope_en(texto)
            pedido = cuerpo.get("max_tokens")
            if n and isinstance(pedido, int) and pedido > n:
                conn.close()
                EST.aprender_tope(c["alias"], n)
                continue
            return conn, resp, texto
        return conn, resp, None

    def candidatos_respaldo(self, cuerpo, cat, nivel, probados, cuantos, margen):
        """Respaldo gratis: modelos sanos de OTROS niveles (ni en lista negra ni en cuarentena ni enfriados) con
        proveedor y clave, y en cuyo contexto cabe la petición. Primero los que menos fallan en la ventana."""
        ahora = time.time()
        vistos = set(probados) | set(cat["niveles"].get(nivel, []))
        lista = []
        for niv, aliases in cat["niveles"].items():
            if niv == nivel:
                continue
            for a in aliases:
                if a in vistos or a not in cat["modelos"]:
                    continue
                vistos.add(a)
                c = dict(cat["modelos"][a], alias=a)
                if not EST.disponible(a, ahora) or EST.vetado(a, cat, ahora):
                    continue
                prov = cat["proveedores"].get(c["proveedor"])
                if not prov or not url_destino_ok(prov.get("url", "")):
                    continue
                if prov.get("auth") != "ninguna" and not obtener_clave(prov.get("clave")):
                    continue
                ctx = c.get("ctx") or 0
                if ctx and int(ctx * margen) - estimar_para(cuerpo, prov) < 1024:
                    continue
                lista.append((EST.tasa_fallo(a), len(lista), c))
        lista.sort(key=lambda x: (x[0], x[1]))
        return [c for _, _, c in lista[:cuantos]]

    def servir_libre(self, cuerpo, pedido, cands, nivel, cat, t0, respaldo=True):
        cfg = cat.get("config", {})
        margen = cfg.get("margen_contexto", 0.92)
        primer, lectura = plazos(cfg)
        n_respaldo = int(cfg.get("respaldo_libre", 0) or 0)   # cuántos gratis de otros niveles probar al final
        est_tokens = estimar_para(cuerpo, {})   # lo que recibe un proveedor que poda (casi todos)
        pide = cuerpo.get("max_tokens") if isinstance(cuerpo.get("max_tokens"), int) else None
        ahora = time.time()
        # Lista negra (catalogo.json) y cuarentena automática: no se intentan, ni al final de la cola.
        vetados = {c["alias"]: v for c in cands for v in [EST.vetado(c["alias"], cat, ahora)] if v}
        if nivel is None and cands and len(vetados) == len(cands):
            a = cands[0]["alias"]
            registrar({"modo": "libre", "pedido": pedido, "nivel": None, "destino": None, "status": "vetado",
                       "ms": int((time.time() - t0) * 1000), "est_tokens": est_tokens, "intentos": [],
                       "vetado": vetados[a][0]})
            return self.error_anthropic(400, "invalid_request_error",
                                        f"El modelo {a} no se usa ahora, está en {vetados[a][1]}. "
                                        "Pide un nivel (libre/medio, libre/rapido...) y el router elige uno sano.")
        cands = [c for c in cands if c["alias"] not in vetados]
        activos = [c for c in cands if EST.disponible(c["alias"], ahora)]
        orden = activos + [c for c in cands if c not in activos]
        intentos: list[tuple[str, object]] = []
        tiempos: dict[int, int] = {}   # posición en intentos -> ms que costó ese intento fallido
        probados: set[str] = set()
        max_ctx = 0
        hubo_ctx = False   # alguna vez la petición no cupo: eso se arregla compactando, no esperando
        msg400 = None      # el primer 400 que no era de contexto, para devolverlo tal cual si todos dan 400

        def cola():
            for c in orden:
                yield c, False
            if nivel and n_respaldo > 0:
                for c in self.candidatos_respaldo(cuerpo, cat, nivel, probados, n_respaldo, margen):
                    yield c, True

        def fallido(alias, estado, t1=None):
            if t1 is not None:
                tiempos[len(intentos)] = int((time.time() - t1) * 1000)
            intentos.append((alias, estado))

        def lista_intentos():
            return [[a, s, tiempos[i]] if i in tiempos else [a, s] for i, (a, s) in enumerate(intentos)]

        for c, de_respaldo in cola():
            probados.add(c["alias"])
            prov = cat["proveedores"].get(c["proveedor"])
            if not prov or not url_destino_ok(prov.get("url", "")):
                fallido(c["alias"], "sin-proveedor")
                continue
            ctx = c.get("ctx") or 0
            max_ctx = max(max_ctx, ctx)
            cuerpo_c = cuerpo
            if ctx:
                # entrada + salida tienen que caber en el contexto: si sobra poco se rechaza, si no se recorta la salida
                disponible = int(ctx * margen) - estimar_para(cuerpo, prov)
                if disponible < 1024:
                    hubo_ctx = True
                    fallido(c["alias"], "contexto")
                    continue
                if pide and pide > disponible:
                    cuerpo_c = dict(cuerpo, max_tokens=disponible)
            clave = obtener_clave(prov.get("clave"))
            if not clave and prov.get("auth") != "ninguna":
                fallido(c["alias"], "sin-clave")
                continue
            if not EST.reclamar(c["alias"]):
                continue   # sale de cuarentena y otra petición ya está haciendo su intento de prueba
            t1 = time.time()
            try:
                conn, resp, leido = self.llamar_candidato(cuerpo_c, c, prov, clave or "", primer)
            except Exception as e:
                EST.fallo(c["alias"], 0, type(e).__name__, None, causa="red-" + type(e).__name__)
                fallido(c["alias"], "red-" + type(e).__name__, t1)
                continue
            if resp.status >= 400:
                texto = leido if leido is not None else resp.read(4096).decode("utf-8", "replace")
                ra = resp.getheader("Retry-After")
                reset = resp.getheader("X-RateLimit-Reset")
                conn.close()
                if resp.status == 400 and CTX_400.search(texto):
                    hubo_ctx = True  # no es culpa del modelo: no se enfría
                    EST.soltar(c["alias"])
                    fallido(c["alias"], "contexto400")
                    continue
                if resp.status == 400 and msg400 is None:
                    msg400 = texto
                EST.fallo(c["alias"], resp.status, texto, ra, reset)
                fallido(c["alias"], resp.status, t1)
                continue
            extra = {"x-libre-modelo": c["alias"], "x-libre-proveedor": c["proveedor"], "x-libre-id": c["id"],
                     "x-libre-nivel": nivel or "", "x-libre-intentos": ",".join(f"{a}:{s}" for a, s in intentos)}
            if de_respaldo:
                extra["x-libre-respaldo-de"] = nivel
            # Un 200 solo vale si es una respuesta de modelo (línea 8): un portal cautivo o una página de error con 200
            # no se reenvía al cliente, se cuenta como fallo y se prueba otro gratis del mismo nivel.
            leido_ok = None
            previo = b""
            sintetico = None   # (cuerpo, tipo) de una respuesta que el router tradujo desde otro formato
            pide_stream = cuerpo.get("stream") is True
            if prov.get("formato") == "openai":
                # Un proveedor OpenAI siempre contesta sin streaming: se traduce el mensaje entero y, si el cliente
                # pidió stream, se sintetiza el SSE de Anthropic a partir de él.
                poner_plazo(conn, lectura)
                try:
                    bruto = resp.read(MAX_CUERPO)
                except Exception:
                    bruto = b""
                msg = openai_a_anthropic(bruto, c)
                valida = msg is not None
                if valida:
                    sintetico = ((sse_de_mensaje(msg), "text/event-stream; charset=utf-8") if pide_stream else
                                 (json.dumps(msg, ensure_ascii=False).encode("utf-8"), "application/json"))
            else:
                if pide_stream or "text/event-stream" in (resp.getheader("Content-Type") or ""):
                    # Se decide por los primeros bytes REALES del cuerpo, no por la cabecera ni con un peek (en un cuerpo
                    # chunked el peek devuelve el tamaño del trozo y marcaba como rotos los streams buenos).
                    # Hasta el primer byte del cuerpo vale el plazo de primer byte: cabeceras y silencio es colgado.
                    try:
                        previo = leer_inicio(resp)
                    except TimeoutError:
                        conn.close()
                        EST.fallo(c["alias"], 0, "TimeoutError", None, causa="red-TimeoutError")
                        fallido(c["alias"], "red-TimeoutError", t1)
                        continue
                poner_plazo(conn, lectura)
                if previo.lstrip().startswith(INICIO_SSE):
                    valida = True
                else:
                    try:
                        leido_ok = previo + resp.read(MAX_CUERPO)
                    except Exception:
                        leido_ok = previo
                    previo = b""
                    valida = es_respuesta_modelo(leido_ok)
            if not valida:
                conn.close()
                EST.fallo(c["alias"], 200, "respuesta que no es de un modelo", None, causa="rota")
                fallido(c["alias"], "rota", t1)
                continue
            if sintetico is not None:
                total, cabeza, cola_b, cortado = self.devolver_sintetico(sintetico[0], sintetico[1], extra)
            elif leido_ok is not None:
                total, cabeza, cola_b, cortado = self.devolver_cuerpo(resp, leido_ok, extra)
            else:
                total, cabeza, cola_b, cortado = self.reenviar(resp, extra, previo)
            conn.close()
            ms = int((time.time() - t1) * 1000)
            tin, tout = sacar_tokens(cabeza, cola_b)
            if cortado:
                # el cliente ya recibió media respuesta: no se puede repetir, pero ese modelo se aparta un rato
                EST.fallo(c["alias"], 0, "el stream se cortó a medias", None, causa="cortado")
            else:
                EST.ok(c["alias"], ms, tin, tout)
            fila = {"modo": "libre", "pedido": pedido, "nivel": nivel, "destino": c["alias"],
                    "status": "cortado" if cortado else resp.status, "ms": ms, "bytes": total,
                    "tokens_in": tin, "tokens_out": tout, "est_tokens": est_tokens,
                    "intentos": lista_intentos()}
            if de_respaldo:
                fila["respaldo_de"] = nivel
            registrar(fila)
            return
        # ninguno pudo servirla
        registrar({"modo": "libre", "pedido": pedido, "nivel": nivel, "destino": None, "status": "fallo",
                   "ms": int((time.time() - t0) * 1000), "est_tokens": est_tokens,
                   "intentos": lista_intentos()})
        if respaldo and self.es_hibrida():
            # Línea 8: fallaron todos los gratis del nivel y la sesión es híbrida: la misma petición, con Sonnet 5.5
            crudo = json.dumps(dict(cuerpo, model=MODELO_RESPALDO), ensure_ascii=False).encode("utf-8")
            return self.pasar_anthropic(crudo, MODELO_RESPALDO, t0, auto=False,
                                        registro={"respaldo": MODELO_RESPALDO, "nivel": nivel, "pedido_original": pedido})
        estados = [s for _, s in intentos]
        solo_ctx = bool(estados) and all(s in ("contexto", "contexto400") for s in estados)
        solo_400 = bool(estados) and all(s in ("contexto", "contexto400", 400) for s in estados)
        if solo_ctx or (solo_400 and hubo_ctx):
            # Claude Code entiende este mensaje y compacta la conversación en vez de reintentar
            return self.error_anthropic(400, "invalid_request_error",
                                        f"prompt is too long: {est_tokens} tokens > {max_ctx or max(est_tokens - 1, 1)} maximum")
        if solo_400 and msg400:
            return self.error_anthropic(400, "invalid_request_error", _limpiar(msg400, 300))
        restantes = [f["hasta"] - time.time() for _, f in EST.frios() if f["hasta"] > time.time()]
        espera = int(max(5, min(60, min(restantes) if restantes else 30)))
        resumen = ", ".join(f"{a}={s}" for a, s in intentos) or "sin candidatos"
        if vetados:
            resumen += f" · {len(vetados)} fuera por lista negra o cuarentena"
        return self.error_anthropic(429, "rate_limit_error",
                                    f"Modelos libres del nivel {nivel or '?'} sin respuesta ({resumen}).",
                                    {"retry-after": espera, "x-libre-intentos": resumen})

    def devolver_leido(self, resp, cuerpo: bytes, registro: dict | None = None):
        """Devuelve tal cual una respuesta de error de Anthropic que ya se leyó entera."""
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in NO_DEVOLVER:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("x-libre-modelo", "anthropic")
        self.end_headers()
        self.wfile.write(cuerpo)
        registrar(dict({"modo": "anthropic", "destino": "anthropic", "status": resp.status, "bytes": len(cuerpo)},
                       **(registro or {})))

    def es_hibrida(self) -> bool:
        """Sesión híbrida: el cliente manda su credencial real de Anthropic. Una sesión de claude-libre (cabecera
        x-libre-sesion, «Bearer local», clave «local» o ninguna credencial) NUNCA sale a Anthropic."""
        if (self.headers.get("x-libre-sesion") or "").strip().lower() == "libre":
            return False
        auth = (self.headers.get("authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip().lower() not in ("", "local")
        clave = (self.headers.get("x-api-key") or "").strip()
        return clave.lower() not in ("", "local")

    def pasar_anthropic(self, crudo: bytes | None, pedido: str, t0: float, auto: bool = True, registro: dict | None = None):
        cab = {k: v for k, v in self.headers.items() if k.lower() not in NO_COPIAR}
        cab["Accept-Encoding"] = "identity"
        if crudo is not None:
            cab["Content-Length"] = str(len(crudo))
        u = urlsplit(ANTHROPIC_URL)
        clase = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        try:
            conn = clase(u.hostname, u.port, timeout=600)
            conn.request(self.command, self.path, body=crudo, headers=cab)
            resp = conn.getresponse()
        except Exception as e:
            return self.error_anthropic(502, "api_error", f"router: no llego a Anthropic ({type(e).__name__})")
        if (auto and EST.auto_libre and crudo is not None and resp.status in (400, 402, 403, 429)
                and self.path.split("?")[0].endswith("/messages")):
            leido = resp.read(65536)
            texto = leido.decode("utf-8", "replace")
            if AGOTADO.search(texto):
                conn.close()
                with EST.lock:
                    EST.modo = "libre"
                    EST.nota = "Pasó solo a modo libre a las " + time.strftime("%H:%M") + ": " + _limpiar(texto, 100)
                EST.guardar()
                registrar({"modo": "anthropic", "evento": "auto-libre", "status": resp.status, "motivo": _limpiar(texto, 160)})
                try:
                    cuerpo = json.loads(crudo)
                    if isinstance(cuerpo, dict):
                        cat = CAT.get()
                        _, cands, nivel = resolver(cuerpo.get("model", ""), cat, "libre")
                        return self.servir_libre(cuerpo, cuerpo.get("model", ""), cands or [], nivel, cat, t0, respaldo=False)
                except Exception:
                    pass
                return self.error_anthropic(429, "rate_limit_error",
                                            "Créditos de Anthropic agotados: el router pasó a modo libre. Repite la petición.",
                                            {"retry-after": 5})
            conn.close()
            return self.devolver_leido(resp, leido, registro)
        total, cabeza, cola, _ = self.reenviar(resp, {"x-libre-modelo": "anthropic"})
        conn.close()
        tin, tout = sacar_tokens(cabeza, cola)
        lee, escribe = sacar_cache(cabeza, cola)
        medida = {"cache_lee": lee, "cache_escribe": escribe, "sg_resp": self.sg_visto}
        try:
            cuerpo = json.loads(crudo) if crudo else None
            if isinstance(cuerpo, dict):
                medida["sg_pide"] = "safeguards" in cuerpo
                medida["est_visible"] = estimar_visible(cuerpo)
                medida["n_herr"] = len(cuerpo.get("tools") or [])
                medida["n_diferidas"] = sum(1 for t in cuerpo.get("tools") or [] if t.get("defer_loading"))
                if medida["n_herr"]:  # el clasificador y las llamadas de fondo no llevan herramientas
                    medida["reparto"] = reparto(cuerpo)
        except Exception:
            pass
        registrar(dict({"modo": "anthropic", "pedido": pedido, "destino": "anthropic", "status": resp.status,
                        "ms": int((time.time() - t0) * 1000), "bytes": total, "tokens_in": tin, "tokens_out": tout},
                       **medida, **(registro or {})))


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows SO_REUSEADDR deja que dos procesos escuchen a la vez en el mismo puerto (medido: dos routers vivos):
    # allí se pide el puerto en exclusiva.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main() -> None:
    global CAT, POT
    ap = argparse.ArgumentParser(description="Router local de modelos libres para Claude Code")
    ap.add_argument("--puerto", type=int, default=int(os.environ.get("MODELOS_LIBRES_PUERTO", 8795)))
    ap.add_argument("--catalogo", default=os.environ.get("MODELOS_LIBRES_CATALOGO")
                    or str(Path(__file__).resolve().parent.parent / "catalogo.json"))
    ap.add_argument("--potencia", default=os.environ.get("MODELOS_LIBRES_POTENCIA") or str(RUTA_POTENCIA))
    ap.add_argument("--modo", choices=["libre", "anthropic"], help="modo general (por defecto el guardado, o anthropic)")
    ap.add_argument("--auto", action="store_true", help="si Anthropic se queda sin créditos, pasar solo a modo libre")
    args = ap.parse_args()
    for flujo in (sys.stdout, sys.stderr):
        try:
            if not flujo.isatty():
                flujo.reconfigure(encoding="utf-8")  # en una tubería de Windows saldría en cp1252 y se verían «est?»
        except Exception:
            pass
    CAT = Catalogo(args.catalogo)
    POT = Potencia(args.potencia)
    if args.modo:
        with EST.lock:
            EST.modo = args.modo
        EST.guardar()
    if args.auto:
        with EST.lock:
            EST.auto_libre = True
        EST.guardar()
    try:
        srv = Servidor(("127.0.0.1", args.puerto), Manejador)
    except OSError as e:
        # El puerto ya lo usa otro router u otro programa: se sale sin dejar nada a medias.
        print(f"El puerto {args.puerto} ya está en uso ({e.strerror or e}); no arranco otro router.", file=sys.stderr, flush=True)
        sys.exit(2)
    EST.sembrar()   # la ventana de 24 h de cada modelo sale de la cola del log (solo si este router se queda el puerto)
    try:
        HOME_LIBRE.mkdir(parents=True, exist_ok=True)
        RUTA_PID.write_text(str(os.getpid()), encoding="utf-8")
        atexit.register(lambda: RUTA_PID.exists() and RUTA_PID.read_text(encoding="utf-8") == str(os.getpid())
                        and RUTA_PID.unlink())
    except Exception:
        pass
    print(f"modelos-libres {VERSION} en http://127.0.0.1:{args.puerto}/_libre/ · modo general {EST.modo}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
