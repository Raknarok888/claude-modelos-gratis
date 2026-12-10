#!/usr/bin/env python3
"""Driver de opencode: hace tareas de código con modelos GRATIS de opencode, sin ventana y sin ConPTY.

opencode tiene `run --format json` (una línea JSON por evento), así que no hace falta manejar su pantalla. Un proceso
servidor separado (sin consola) lanza `opencode run`, lee los eventos y deja todo en ~/.opencode-mod/trabajos/<id>/
(estado.json, progreso.log, eventos.jsonl, logs.txt, final.md). Contrato: opencode/CONTRATO.md.

Uso:
  python oc.py hacer  --cwd DIR (--archivo F | --texto T) [--modelo auto|<id>] [--plazo-min 40] [--max-s 540]
  python oc.py lanzar --cwd DIR (--archivo F | --texto T) [--modelo auto|<id>] [--plazo-min 40]
  python oc.py esperar ID [--max-s 540]      progreso nuevo; acaba con «ESTADO: trabajando|hecho|plazo|parado|error»
  python oc.py parar ID                      mata por PID exacto (solo si es nuestro)
  python oc.py estado [ID]                   JSON del trabajo; sin ID: modo, modelos y últimos trabajos
  python oc.py probar [--modelo X ...] [--fondo]   tarea mínima por modelo; apunta disponibles.json
  python oc.py modelos                       lista blanca ordenada con nota y disponibilidad

Regla de dinero: solo modelos de 0 $ (lista blanca). Un id fuera de la lista no se ejecuta nunca; un coste > 0 en
cualquier step_finish mata el intento y no se prueba otro modelo.
"""
import argparse
import ctypes
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# --- constantes

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000
FLAGS_SERVIDOR = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW

REAL = Path("__HOME__/AppData/Roaming/npm/node_modules/opencode-ai/node_modules/opencode-windows-x64/bin/"
            "opencode.exe")
# opencode 2.2.5 cambió el paquete: el exe vive en @opencode/cli (el shim opencode.cmd llama a este)
REAL_NUEVO = Path("__HOME__/AppData/Roaming/npm/node_modules/@opencode/cli/bin/opencode.exe")
# Permisos del hijo (1.19.5): ninguna regla queda en «ask» (en `run` un ask puede colgar el trabajo): el "*" inicial
# lo permite todo y lo que importa va explícito detrás (las reglas posteriores mandan sobre las anteriores).
CONFIG_HIJO = {"autoupdate": False, "share": "disabled",
               "permission": {"*": "allow", "external_directory": "deny", "doom_loop": "deny"}}

OLLAMA_GRATIS = {"ollama-cloud/gemma4:31b", "ollama-cloud/gpt-oss:120b", "ollama-cloud/gpt-oss:20b",
                 "ollama-cloud/nemotron-3-ultra"}

# Modelos por las claves gratis del router (NVIDIA NIM, Google AI Studio): opencode los lista si recibe la clave en el
# entorno del hijo. id → (variable de entorno de opencode, nombre en ~/.modelos-libres/claves.json). Solo la clave del
# modelo que corre. Su `cost` es el precio de lista que opencode calcula, no un cobro (la clave es de la capa gratis),
# así que no activa la regla `cobra`; en final.md sale como coste estimado.
PROPIOS = {
    "nvidia/z-ai/glm-5.3": ("NVIDIA_API_KEY", "nvidia"),
    "nvidia/nvidia/nemotron-3-ultra-550b-a55b": ("NVIDIA_API_KEY", "nvidia"),
    "nvidia/deepseek-ai/deepseek-v4.1-flash": ("NVIDIA_API_KEY", "nvidia"),
    "google/gemini-3.5-flash-lite": ("GOOGLE_GENERATIVE_AI_API_KEY", "gemini"),
}


def clave_propia(modelo):
    """Clave gratis del router para un modelo de PROPIOS, o None. Nunca se imprime."""
    if modelo not in PROPIOS:
        return None
    ruta = Path(os.environ.get("OC_CLAVES") or Path.home() / ".modelos-libres" / "claves.json")
    try:
        v = json.loads(ruta.read_text(encoding="utf-8")).get(PROPIOS[modelo][1])
    except (OSError, ValueError, AttributeError):
        return None
    return v if isinstance(v, str) and v else None


# Cadena automática (contrato 28-10): solo los modelos free de opencode, en este orden (medido el 28-10: 8 de 8 responden
# con opencode 1.19.5 en 4-6 s, coste 0). Un -free nuevo que aparezca en `opencode models opencode` va al final; uno que
# desaparezca sale solo. Es también la lista de respaldo si `opencode models` falla.
ORDEN_FREE = ["opencode/deepseek-v4.1-flash-free", "opencode/big-pickle",
              "opencode/mimo-v2.6-flash-free", "opencode/nemotron-3.5-super-vl-free",
              "opencode/nemotron-3.5-lightning-free", "opencode/flint-40b-free", "opencode/beam-free",
              # 23-11, opencode 2.2.5: glm-5.3-flash-free ya no existe; estos tres son nuevos y van al final, sin medir
              "opencode/hy4-flash-free", "opencode/iceman-free", "opencode/tidepool-alpha-free"]  # sin medir
LISTA_INTERNA = [(m, None) for m in ORDEN_FREE]
CACHE_FREE_S = 3600
REFRESCO_TOPE_S = 20

FINALES = ("hecho", "plazo", "parado", "error")
SONDEO_S = 2.0       # cada cuánto mira `esperar`
VIGILA_S = 0.3       # cada cuánto mira el servidor al hijo
MENSAJE_LARGO = 6000
HINT_REINTENTO = "Puede haber cambios de un intento anterior: mira git diff antes de empezar."
MENSAJE_ADJUNTO = ("Lee el archivo adjunto y haz exactamente lo que pide. Al terminar, resume en 3 líneas qué "
                   "archivos cambiaste y cómo lo comprobaste.")

CUOTA = [re.compile(p, re.I) for p in (
    r"Free usage limit reached", r"monthly usage limit", r"not included in your free usage",
    r"rate[ -]?limit", r"too many requests", r"(?:status(?:code)?|http/?[\d.]*|error|code)\W{0,3}429(?!\d)", r"(?<!\d)429 too many",
    r"overload", r"quota exceeded", r"exceeded your current quota", r"RESOURCE_EXHAUSTED", r"retry in \d",
    r"retry[- ]after", r"at capacity", r"temporarily")]
# Límites que no se arreglan esperando (mensual, del plan): se pasa al siguiente modelo sin esperar.
CUOTA_PERMANENTE = re.compile(r"Free usage limit reached|monthly usage limit|not included in your free usage", re.I)
_ESPERA_SIM = [3]  # espera_s de simular.json para el corte tras_pasos (lo fija el servidor)
# Tope de TODA la cuenta gratis de Zen (visto el 28-10 a las 21:38): lo dan a la vez los 8 free; no es de un modelo.
ZEN_TOPE = re.compile(r"Free usage limit reached", re.I)
ZEN_ENFRIAR_S = 30 * 60
ZEN_SONDEO_S = 10
AVISO_ZEN = ("se acabó el uso gratis de opencode por ahora (límite de opencode, no de un modelo) · vuelve solo cuando lo "
             "reponga · mientras, usa /freebuff o `modelo <otro gratis>`")
CLAVE_CADUCADA = re.compile(r"api key (?:has )?expired|key (?:has )?expired|expired api key", re.I)
ESPERA_AVISO = [re.compile(p, re.I) for p in (
    r"retry in (\d+(?:\.\d+)?)\s*(ms|sec\w*|s|min\w*|m)?",
    r"retry[- ]after\W{0,4}(\d+(?:\.\d+)?)\s*(ms|sec\w*|s|min\w*|m)?",
    r"(?:try again|wait)\D{0,12}(\d+(?:\.\d+)?)\s*(ms|sec\w*|s|min\w*|m)\b")]
ESPERA_DEFECTO_S = 20
ESPERA_TOPE_S = 120
# Fallo por un proxy local que corta el CONNECT (T10, CONSOLA_PROXY_MOTOR): cuenta como cuota, y solo cuando el hijo
# va con proxy (sin él, un fallo de red cualquiera sigue siendo lo que era).
CUOTA_PROXY = re.compile(r"proxy|tunnel", re.I)
CUOTA_PROXY_ESTRICTO = re.compile(r"ECONNREFUSED|connection refused|Unable to connect|fetch failed|ConnectionRefused", re.I)
NO_DISPONIBLE = re.compile(r"Model is unavailable|model not found|not supported|unavailable|(?<!\w)410(?!\w)|(?<!\w)gone(?!\w)|retired|"
                           r"deprecated|no longer (?:available|supported)|not found|does not exist", re.I)


# --- lista blanca (regla de dinero)

def permitido(modelo) -> bool:
    """True si el id es de 0 $: termina en -free o :free, es big-pickle o está en OLLAMA_GRATIS."""
    if not isinstance(modelo, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]+", modelo):
        return False
    return modelo.endswith(("-free", ":free")) or modelo == "opencode/big-pickle" or modelo in OLLAMA_GRATIS or modelo in PROPIOS


def exigir(modelo):
    if not permitido(modelo):
        raise SystemExit(f"modelo «{modelo}» fuera de la lista blanca (solo modelos de 0 $): no se ejecuta")


def _clave_orden(par):
    return (par[1] is None, -(par[1] or 0))


def es_free_opencode(m) -> bool:
    return isinstance(m, str) and m.startswith("opencode/") and (m.endswith("-free") or m == "opencode/big-pickle") \
        and permitido(m)


def ordenar_free(ids):
    """ORDEN_FREE primero (solo los que siguen existiendo), los -free nuevos detrás en el orden en que llegan."""
    ids = [m for m in dict.fromkeys(ids) if es_free_opencode(m)]
    return [m for m in ORDEN_FREE if m in ids] + [m for m in ids if m not in ORDEN_FREE]


def _listar_opencode(timeout_s=20):
    """Ids de `opencode models` (2.2.5: sin argumentos; `models opencode` ya solo escribe la ayuda), o None si falla. Salida a archivo, Popen + wait(timeout) y taskkill del PID
    propio (con capture_output los nietos de opencode tienen la tubería y no vuelve nunca en Windows)."""
    tmp = Path(tempfile.mkdtemp(prefix="oc_models_"))
    try:
        with open(tmp / "out.txt", "wb") as fo, open(tmp / "err.txt", "wb") as fe:
            proc = subprocess.Popen(binario() + ["models"], cwd=str(tmp), stdin=subprocess.DEVNULL,
                                    stdout=fo, stderr=fe, env=env_hijo(cwd=str(tmp)), creationflags=CREATE_NO_WINDOW)
            try:
                proc.wait(timeout_s)
            except subprocess.TimeoutExpired:
                matar_arbol(proc.pid)
                return None
        if proc.returncode not in (0, None):
            return None
        txt = (tmp / "out.txt").read_text(encoding="utf-8", errors="replace")
        ids = [l.strip() for l in txt.splitlines() if re.fullmatch(r"[A-Za-z0-9._:/-]+/[A-Za-z0-9._:/-]+", l.strip())]
        return ids or None
    except (OSError, SystemExit):
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def refrescar_lista(ahora=None):
    """Relee `opencode models opencode` (tope duro REFRESCO_TOPE_S) y escribe la caché. Devuelve la lista o None."""
    ahora = time.time() if ahora is None else ahora
    libres = ordenar_free(_listar_opencode(REFRESCO_TOPE_S) or [])
    if not libres:
        return None
    try:
        _escribir_json(home() / "modelos_free.json", {"ts": ahora, "hora": time.strftime("%Y-%m-%d %H:%M:%S"),
                                                      "modelos": libres})
    except OSError:
        pass
    return libres


def _lanzar_refresco():
    """Refresco en segundo plano: proceso aparte sin consola ni tuberías heredadas. Un candado de REFRESCO_TOPE_S + 10 s
    evita lanzar varios. Nunca bloquea ni falla hacia fuera."""
    try:
        cand = home() / "refresco.lock"
        if cand.is_file() and time.time() - cand.stat().st_mtime < REFRESCO_TOPE_S + 10:
            return
        home().mkdir(parents=True, exist_ok=True)
        cand.write_text(str(os.getpid()), encoding="utf-8")
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_refrescar"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=FLAGS_SERVIDOR)
    except (OSError, SystemExit):
        pass


def modelos_free_opencode(ahora=None, sincrono=False):
    """Cadena automática, SIN esperar a opencode: caché (aunque esté vieja) o, si no hay, ORDEN_FREE. Si la caché falta o
    pasó 1 h, lanza el refresco en segundo plano (la próxima vez ya está). `sincrono=True` (pruebas): refresca aquí."""
    ahora = time.time() if ahora is None else ahora
    c = _leer_json(home() / "modelos_free.json")
    hay = isinstance(c.get("modelos"), list) and c["modelos"]
    fresca = hay and ahora - float(c.get("ts", 0)) < CACHE_FREE_S
    if not fresca:
        if sincrono:
            nueva = refrescar_lista(ahora)
            if nueva:
                return nueva
        else:
            _lanzar_refresco()
    if hay:
        return ordenar_free(c["modelos"]) or list(ORDEN_FREE)
    return list(ORDEN_FREE)


def cargar_lista():
    """[(nombre_opencode, nota)] de la cadena automática: solo los free de opencode (modelos_free_opencode), sin nota.
    Ganchos de prueba: OC_MODELOS_FREE (ids separados por coma) y MODELOS_LIBRES_POTENCIA (entradas oc:* de ese JSON,
    ordenadas por nota); en producción no está ninguno de los dos."""
    forzada = os.environ.get("OC_MODELOS_FREE")
    if forzada:
        return [(m.strip(), None) for m in forzada.split(",") if m.strip() and permitido(m.strip())]
    ruta = os.environ.get("MODELOS_LIBRES_POTENCIA")
    if ruta:
        pares = []
        try:
            modelos = json.loads(Path(ruta).read_text(encoding="utf-8")).get("modelos", {})
            for k, v in modelos.items():
                if k.startswith("oc:") and isinstance(v, dict) and v.get("nombre_opencode"):
                    nota = (v.get("notas") or {}).get("codigo-agentes")
                    pares.append((v["nombre_opencode"], nota if isinstance(nota, (int, float)) else None))
        except (OSError, ValueError, AttributeError):
            pares = []
        pares = [p for p in pares if permitido(p[0])]
        if pares:
            return sorted(pares, key=_clave_orden)  # estable: empates en el orden de la lista
    return [(m, None) for m in modelos_free_opencode()]


# --- carpeta compartida

def home() -> Path:
    return Path(os.environ.get("OC_HOME") or Path.home() / ".opencode-mod")


def dir_trabajos() -> Path:
    return home() / "trabajos"


def _leer_json(p: Path, defecto=None):
    for _ in range(10):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {} if defecto is None else defecto
        except (OSError, ValueError):
            time.sleep(0.1)
    return {} if defecto is None else defecto


def _escribir_json(p: Path, datos):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    for _ in range(50):  # Windows: un lector o el antivirus pueden tener el archivo abierto un rato
        try:
            os.replace(tmp, p)
            return
        except OSError:
            time.sleep(0.1)
    os.replace(tmp, p)


def leer_disponibles() -> dict:
    return _leer_json(home() / "disponibles.json")


def apuntar_disponible(modelo, ok, motivo, segundos, ruta=None):
    """Apunta el resultado de un modelo en disponibles.json (o en `ruta`: el estado de lo simulado)."""
    ruta = ruta or home() / "disponibles.json"
    d = _leer_json(ruta)
    d[modelo] = {"ok": bool(ok), "motivo": motivo, "hora": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "ts": int(time.time() * 1000), "segundos": round(segundos, 1)}
    _escribir_json(ruta, d)


def enfriado(entrada, ahora_ms=None, horas=None) -> bool:
    """Un modelo con ok:false apuntado hace menos de OC_ENFRIAR_H horas se salta en auto."""
    if not isinstance(entrada, dict) or entrada.get("ok") is not False:
        return False
    if entrada.get("motivo") == "cobra":
        return True  # un modelo que cobró no vuelve nunca solo
    if horas is None and entrada.get("motivo") == "cuota":
        # una cuota por minuto o una saturación pasan en minutos (un modelo retirado: ver retirado_vigente)
        horas = float(os.environ.get("OC_ENFRIAR_CUOTA_MIN", 10)) / 60
    horas = float(os.environ.get("OC_ENFRIAR_H", 3)) if horas is None else horas
    ahora_ms = int(time.time() * 1000) if ahora_ms is None else ahora_ms
    return ahora_ms - int(entrada.get("ts", 0)) < horas * 3600 * 1000


RETIRADO_H = 24


def retirado_vigente(modelo, entrada, ahora_ms=None) -> bool:
    """Un modelo que dio «no disponible» (410, not found, unavailable) sale de la cadena hasta que el refresco de
    `opencode models` lo vuelva a listar DESPUÉS del fallo Y hayan pasado RETIRADO_H horas (la lista se rehace sola)."""
    if not isinstance(entrada, dict) or entrada.get("ok") is not False or entrada.get("motivo") != "no disponible":
        return False
    ahora_ms = int(time.time() * 1000) if ahora_ms is None else ahora_ms
    ts = int(entrada.get("ts", 0))
    if ahora_ms - ts < RETIRADO_H * 3600 * 1000:
        return True
    c = _leer_json(home() / "modelos_free.json")
    return not (float(c.get("ts", 0)) * 1000 > ts and modelo in (c.get("modelos") or []))


def candidatos(lista, disponibles, ahora_ms=None, horas=None, enfriados_al_final=False):
    """Nombres de la lista, en orden, sin los enfriados ni los retirados. Con `enfriados_al_final` (--consola) los
    enfriados no se quitan: van detrás, del fallo más antiguo al más reciente (los que cobraron, los últimos); los
    retirados no vuelven hasta que se cumpla retirado_vigente."""
    lista = [(m, n) for m, n in lista if not retirado_vigente(m, disponibles.get(m), ahora_ms)]
    buenos = [m for m, _ in lista if not enfriado(disponibles.get(m), ahora_ms, horas)]
    if not enfriados_al_final:
        return buenos
    frios = [m for m, _ in lista if m not in buenos]
    frios.sort(key=lambda m: int((disponibles.get(m) or {}).get("ts", 0)))
    return buenos + frios


# --- binario, mensaje y eventos (funciones puras)

_SHIM_EXE = re.compile(r'"((?:%~?dp0%?\\?)?[^"%]*?\.exe)"', re.I)


def _exe_de_shim(ruta):
    """Si `ruta` es un shim .cmd/.bat de npm, el .exe al que llama (si existe); si no, None."""
    ruta = Path(ruta)
    if ruta.suffix.lower() not in (".cmd", ".bat"):
        return None
    try:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for m in _SHIM_EXE.finditer(texto):
        rel = re.sub(r"^%~?dp0%?\\?", "", m.group(1), flags=re.I)
        cand = Path(rel) if Path(rel).is_absolute() else ruta.parent / rel
        if cand.is_file():
            return cand
    return None


def _mensaje_peligroso(mensaje, es_cmd):
    """True si el mensaje no puede ir en el argv: salto de línea, o (con .cmd/.bat) un carácter que cmd.exe interpreta."""
    return ("\n" in mensaje or "\r" in mensaje or (es_cmd and any(c in mensaje for c in '"&|<>^%!')))


def _mensaje_en_argv(mensaje, adjunto, dlogs, es_cmd):
    """(mensaje, adjunto) seguros para el argv: nunca saltos de línea. Sin adjunto, el texto completo va a
    dlogs/mensaje.md y se manda MENSAJE_ADJUNTO con -f; con adjunto, el mensaje (constante del driver + quizá el hint)
    se aplana a una línea."""
    if not _mensaje_peligroso(mensaje, es_cmd):
        return mensaje, adjunto
    if not adjunto:
        ruta = Path(dlogs) / "mensaje.md"
        ruta.write_text(mensaje, encoding="utf-8")
        return MENSAJE_ADJUNTO, str(ruta)
    plano = " ".join(mensaje.split())
    if es_cmd:
        plano = re.sub(r'["&|<>^%!]', " ", plano)
    return plano, adjunto


def modelo_arrancado(logs):
    """Modelo de la primera línea `> <agente> · <modelo>` de los logs (opencode la imprime al arrancar), o None."""
    limpio = re.sub(r"\x1b\[[0-9;]*m", "", logs)
    m = re.search(r"^\s*>\s+\S+\s+·\s+(\S+)", limpio, re.M)
    return m.group(1) if m else None


def binario():
    """argv base de opencode: env OC_BIN (id. JSON con lista de argv), si no el opencode.exe real, si no el del PATH."""
    v = os.environ.get("OC_BIN")
    if v:
        if v.lstrip().startswith("["):
            return [str(x) for x in json.loads(v)]
        return [v]
    for r in (REAL, REAL_NUEVO):
        if r.is_file():
            return [str(r)]
    w = shutil.which("opencode")
    if w:
        exe = _exe_de_shim(w)
        return [str(exe) if exe else w]
    raise SystemExit("no encuentro opencode (ni OC_BIN, ni el exe de npm, ni opencode en el PATH)")


SECRETO_AJENO = re.compile(r"^(CLAUDE_?CODE|CLAUDECODE|ANTHROPIC_)|(_TOKEN|_SECRET|_PASSWORD)$", re.I)


# Comandos que un modelo gratis no debe lanzar (reglas del usuario: nada que deshaga trabajo sin commitear, no matar por
# nombre, no borrar a lo bruto). Barrera parcial: el bash puede escribir donde quiera; lo que importa se trabaja en
# una copia (feedback_agentes_gratis_solo_copia).
BASH_PROHIBIDO = ["rm *", "rmdir *", "del *", "rd *", "Remove-Item*", "git checkout*", "git reset*", "git clean*",
                  "git stash*", "git push*", "taskkill*", "Stop-Process*", "pkill*", "kill *", "format *"]


def _bash_fuera():
    """Patrones de bash que escriben fuera de la carpeta del trabajo (medido 28-10 con 1.19.5: `external_directory: deny`
    cubre `cp`, pero NO las redirecciones `>` ni `mkdir`). Redirecciones a rutas absolutas, `~`, `$VAR` o `..`, y los
    comandos que crean o mueven cosas con esos destinos. Barrera parcial: un `python -c` o `node -e` puede escribir donde
    quiera; por eso se trabaja en copias."""
    inicios = ["/", "?:", "~", "$", ".."]
    pats = []
    for op in (">", ">>"):
        for i in inicios + ["\\"]:
            for sep in ("", " "):
                for cita in ("", '"', "'"):
                    pats.append(f"*{op}{sep}{cita}{i}*")
    for c in ("mkdir", "touch", "cp", "mv", "tee", "ln", "install", "rsync", "xcopy", "copy", "move", "New-Item",
              "Set-Content", "Out-File", "Add-Content"):
        for i in inicios:
            pats += [f"{c} {i}*", f"{c} * {i}*"]
    return pats


BASH_FUERA = _bash_fuera()


def bash_prohibido(comando, reglas) -> bool:
    """Emula las reglas de bash de opencode (la última que casa manda; `*` = todo, `?` = un carácter, «x *» casa
    también «x» solo) sobre cada comando de una cadena separada por | && || ;. Para las pruebas."""
    def casa(pat, texto):
        cola = pat.endswith(" *")
        base = pat[:-2] if cola else pat
        rx = "".join(".*" if ch == "*" else "." if ch == "?" else re.escape(ch) for ch in base)
        return re.fullmatch(rx + ("(?: .*)?" if cola else ""), texto, re.S) is not None

    for parte in re.split(r"\|\||&&|[|;]", comando):
        parte = parte.strip()
        veredicto = None
        for pat, accion in reglas.items():
            if casa(pat, parte):
                veredicto = accion
        if veredicto == "deny":
            return True
    return False


def permisos_cwd(cwd):
    """Permisos de un trabajo: editar y escribir solo dentro de su carpeta, y bash sin BASH_PROHIBIDO. Sin esto, en una
    carpeta sin .git propio opencode toma como proyecto el repo del home y el modelo puede tocar .claude o la memoria
    (medido 25-10: un modelo escribió fuera de su carpeta y un lector sobrescribió PLAN.md)."""
    # El patrón con la ruta absoluta (C:/…/**) no casa (medido 25-10 y 28-10): opencode evalúa edit contra la ruta
    # relativa al repo con barras normalizadas; `**/<últimas 3 carpetas>/**` sí casa, también con espacios y ñ (medido
    # 28-10 con 1.19.5, siempre que PWD sea la carpeta del trabajo: ver env_hijo). Todo allow o deny, nada en ask.
    partes = Path(cwd).resolve().parts[-3:]
    base = "**/" + "/".join(p.strip("\\/") for p in partes) + "/**"
    bash = {"*": "allow"}
    bash.update({c: "deny" for c in BASH_PROHIBIDO + BASH_FUERA})
    return {"edit": {"*": "deny", base: "allow"}, "bash": bash}


def env_hijo(config=None, modelo=None, cwd=None, proxy=None):
    """Entorno del hijo: el de la sesión sin tokens que opencode no usa (el bash del modelo los podría leer).
    Con `modelo`, small_model = ese mismo modelo gratis: opencode eligiría solo uno de pago (claude-haiku-4.5 por OpenRouter,
    visto el 25-10 al generar el título) para títulos y resúmenes. Con `cwd`, permisos de escritura de permisos_cwd.
    Con `proxy`, HTTPS_PROXY / HTTP_PROXY / ALL_PROXY = proxy solo en este entorno (el del hijo)."""
    e = {k: v for k, v in os.environ.items() if not SECRETO_AJENO.search(k)}
    cfg = json.loads(json.dumps(CONFIG_HIJO if config is None else config))
    if cwd:
        cfg["permission"].update(permisos_cwd(cwd))
    if modelo:
        cfg["small_model"] = modelo
        k = clave_propia(modelo)
        if k:
            e[PROPIOS[modelo][0]] = k
    e["OPENCODE_CONFIG_CONTENT"] = json.dumps(cfg)
    # P3: el hijo no carga nada de Claude Code (skills de ~/.claude/skills, CLAUDE.md, agentes). Medido 28-10: sin esto
    # un modelo cargó la skill `investigar` del usuario y corrió sus scripts.
    for v in ("OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS", "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT",
              "OPENCODE_DISABLE_EXTERNAL_SKILLS"):
        e[v] = "1"
    if cwd:
        # opencode 1.19.5 toma la carpeta de trabajo de la variable PWD (Git Bash la deja puesta con otra carpeta) y no
        # del cwd del proceso: con PWD ajena las reglas de edit se evaluaban contra otra carpeta y bloqueaban dentro.
        e["PWD"] = str(Path(cwd).resolve())
        e.pop("OLDPWD", None)
    if proxy:
        for k in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
            e[k] = proxy
        e.pop("NO_PROXY", None)
        e.pop("no_proxy", None)
    return e


def clasificar(texto: str, status=None, proxy=False) -> str:
    """Motivo (de disponibles.json) de un fallo, a partir del texto del error o del log y su código HTTP."""
    t = texto or ""
    if CLAVE_CADUCADA.search(t):
        return "clave caducada"
    if str(status) == "402" or re.search(r"payment required|insufficient (credit|fund|balance)|\b402\b", t, re.I):
        return "402"
    if str(status) in ("410", "404"):
        return "no disponible"
    if str(status) in ("429", "503", "529") or any(p.search(t) for p in CUOTA):
        return "cuota"
    if proxy and (CUOTA_PROXY.search(t) or CUOTA_PROXY_ESTRICTO.search(t)):
        return "cuota"
    if NO_DISPONIBLE.search(t) or str(status) in ("404", "400"):
        return "no disponible"
    return "error"


ECO_TRABAJO = re.compile(r"\bargs=|service=permission|\bpermission=|\b(?:file|path|pattern)=", re.I)


def sin_eco(texto: str) -> str:
    """Quita de logs.txt las líneas que repiten el encargo, comandos y rutas del propio trabajo."""
    return "\n".join(l for l in texto.splitlines() if not ECO_TRABAJO.search(l))


def herramienta_empezada(texto: str) -> bool:
    """True si el log trae un permiso evaluado: una herramienta acaba de arrancar."""
    return bool(re.search(r"service=permission\b.*\bpermission=\w+", texto))


def aviso_en_log(texto: str, proxy=False):
    """(motivo, línea) del primer aviso de cuota, clave caducada o modelo no disponible en el texto de logs.txt; si no,
    (None, "")."""
    texto = sin_eco(texto)
    for l in texto.splitlines():
        if CLAVE_CADUCADA.search(l):
            return "clave caducada", l.strip()
    if re.search(r"Model is unavailable|has been retired|no longer available", texto, re.I):
        m = re.search(r"Model is unavailable|has been retired|no longer available", texto, re.I)
        return "no disponible", _linea_de(texto, m.start())
    for p in CUOTA:
        m = p.search(texto)
        if m:
            return "cuota", _linea_de(texto, m.start())
    if proxy:
        m = CUOTA_PROXY.search(texto) or CUOTA_PROXY_ESTRICTO.search(texto)
        if m:
            return "cuota", _linea_de(texto, m.start())
    return None, ""


def _linea_de(texto, pos):
    a = texto.rfind("\n", 0, pos) + 1
    b = texto.find("\n", pos)
    return texto[a:b if b >= 0 else len(texto)].strip()


def cuota_en_log(texto: str, proxy=False):
    """Motivo si el texto de logs.txt trae un aviso de cuota o de modelo no disponible; si no, None."""
    return aviso_en_log(texto, proxy)[0]


def espera_aviso(texto):
    """Segundos que pide esperar un aviso de cuota («Please retry in 44.13s», «Retry-After: 30»), con tope de
    ESPERA_TOPE_S. Sin cifra: ESPERA_DEFECTO_S. None si el límite no se arregla esperando (mensual, del plan)."""
    t = texto or ""
    for p in ESPERA_AVISO:
        m = p.search(t)
        if m:
            v = float(m.group(1))
            u = (m.group(2) or "s").lower()
            v = v / 1000 if u == "ms" else v * 60 if u.startswith("m") and u != "ms" else v
            return int(min(ESPERA_TOPE_S, max(1, -(-v // 1))))
    if CUOTA_PERMANENTE.search(t):
        return None
    return ESPERA_DEFECTO_S


def tipo_espera(texto):
    return "saturación" if re.search(r"overload|at capacity|temporarily|503|529", texto or "", re.I) else "cuota"


def modelo_corto(nombre):
    """«nvidia/nvidia/nemotron-3-ultra-550b-a55b» -> «nemotron-3-ultra», como modeloCorto del mod: el id entero sigue en estado.json."""
    n = str(nombre or "")
    n = n[n.rfind("/") + 1:]
    while True:
        m = re.sub(r"[-:]a?\d+(?:\.\d+)?[bm]$", "", n, flags=re.I)
        if m == n or not m:
            return n
        n = m


def _corto(s, n=70):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _relativo(ruta, cwd):
    try:
        return str(Path(ruta).resolve().relative_to(Path(cwd).resolve())).replace("\\", "/")
    except (ValueError, OSError):
        return str(ruta)


HERRAMIENTAS_ESCRIBEN = ("write", "edit", "patch", "multiedit")


def ruta_escrita(ev, cwd=None):
    """Ruta (relativa a cwd si se puede) que un evento tool_use completado escribió o editó; None si no aplica."""
    if ev.get("type") != "tool_use":
        return None
    p = ev.get("part") or {}
    st = p.get("state") or {}
    if str(p.get("tool", "")).lower() not in HERRAMIENTAS_ESCRIBEN or st.get("status") != "completed":
        return None
    inp = st.get("input") or {}
    for k in ("filePath", "file_path", "path"):
        if inp.get(k):
            return _relativo(str(inp[k]), cwd) if cwd else str(inp[k])
    return None


BLOQUEO = re.compile(r"rule which prevents|prevents you from using|permission denied|denied by|not allowed", re.I)


def segundos_tool(ev, previo=None):
    """Duración en segundos de un tool_use: state.time.end - start (ms) o, sin ellos, desde el evento anterior."""
    st = (ev.get("part") or {}).get("state") or {}
    t = st.get("time") or {}
    try:
        if t.get("start") is not None and t.get("end") is not None:
            return max(0.0, (float(t["end"]) - float(t["start"])) / 1000)
    except (TypeError, ValueError):
        pass
    ts = ev.get("timestamp")
    if previo is not None and isinstance(ts, (int, float)):
        return max(0.0, ts / 1000 - previo)
    return 0.0


def linea_paso(ev, n, cwd=None, previo=None):
    """Línea de progreso legible de un tool_use terminado: «paso N · write hola.py · 2 s», con « · bloqueado: fuera de la
    carpeta» o « · error: <motivo corto>» al final cuando toca. None si no es un tool_use terminado (completed/error)."""
    if ev.get("type") != "tool_use":
        return None
    p = ev.get("part") or {}
    st = p.get("state") or {}
    estado = st.get("status")
    if estado not in ("completed", "error"):
        return None
    inp = st.get("input") or {}
    objetivo = ""
    for k in ("filePath", "file_path", "path", "command", "pattern", "url", "query", "description"):
        if inp.get(k):
            objetivo = str(inp[k])
            if k in ("filePath", "file_path", "path") and cwd:
                objetivo = _relativo(objetivo, cwd)
            break
    herramienta = str(p.get("tool", "?"))
    texto = f"paso {n} · {herramienta} {_corto(objetivo, 50)}".rstrip() + f" · {duracion_larga(segundos_tool(ev, previo))}"
    if estado == "error":
        motivo = str(st.get("error") or st.get("output") or "")
        if BLOQUEO.search(motivo):
            donde = ("fuera de la carpeta" if herramienta.lower() in HERRAMIENTAS_ESCRIBEN
                     else "comando no permitido" if herramienta.lower() == "bash" else "permiso denegado")
            texto += f" · bloqueado: {donde}"
        else:
            texto += f" · error: {_corto(motivo, 50) or 'sin detalle'}"
    return texto


def duracion_larga(segundos) -> str:
    """Formato único del tiempo: «16 s» bajo 1 min, «1 min 42 s» hasta 1 h, «1 h 2 min» desde 1 h."""
    s = int(round(segundos))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60} s"
    return f"{s // 3600} h {(s % 3600) // 60} min"


def mensaje_error(ev) -> tuple:
    """(texto, status) de un evento type=error."""
    e = ev.get("error") or {}
    if not isinstance(e, dict):
        return str(e)[:400], None
    d = e.get("data") or {}
    # opencode 2.2.5: {type, message, status, response} sin «data»; antes {name, data: {message, statusCode}}
    texto = " ".join(str(x) for x in (e.get("name") or e.get("type"), d.get("message") or e.get("message"),
                                     d.get("responseBody")) if x)
    return texto[:500], d.get("statusCode") or e.get("status")


def armar_mensaje(texto, hay_cambios_previos=False):
    return (texto + "\n\n" + HINT_REINTENTO) if hay_cambios_previos else texto


# --- procesos

def pid_vivo(pid) -> bool:
    if not pid:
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
    return k, k.OpenProcess(0x1000, False, int(pid))


def creacion_proceso(pid):
    """Hora de creación (epoch) del proceso, o None."""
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
        return ((ft[0].dwHighDateTime << 32) | ft[0].dwLowDateTime) / 1e7 - 11644473600
    finally:
        k.CloseHandle(wintypes.HANDLE(h))


def imagen_proceso(pid) -> str:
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


IMAGENES_NUESTRAS = {"python.exe", "pythonw.exe", "opencode.exe", "node.exe", "cmd.exe"}
VENTANA_ARRANQUE_S = 600


def pid_nuestro(pid, inicio: str) -> bool:
    """El PID sigue siendo del servidor del trabajo: vivo, imagen nuestra y creado poco después de `inicio`."""
    if not pid or not inicio or not pid_vivo(pid):
        return False
    try:
        t0 = time.mktime(time.strptime(inicio, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return False
    creado = creacion_proceso(pid)
    if creado is None or imagen_proceso(pid).lower() not in IMAGENES_NUESTRAS:
        return False
    return t0 - 2 <= creado <= t0 + VENTANA_ARRANQUE_S


def matar_arbol(pid):
    """Cierra un proceso y sus hijos por PID exacto (nunca por nombre). Solo PIDs lanzados o confirmados por nosotros."""
    if pid and pid_vivo(pid):
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)


# --- un intento con un modelo

def _leer_desde(ruta: Path, desde: int):
    """(bytes nuevos hasta el último salto de línea, nuevo offset)."""
    try:
        with open(ruta, "rb") as f:
            f.seek(desde)
            datos = f.read()
    except OSError:
        return b"", desde
    corte = datos.rfind(b"\n") + 1
    return datos[:corte], desde + corte


# Todo en deny deja al modelo sin ninguna herramienta y Zen lo rechaza («Free usage limit reached», retryAfter 24 h, medido
# 23-11): hace falta dejar una. Queda solo `execute` (JavaScript restringido: sin fs, sin process, sin require).
CONFIG_SIN_HERRAMIENTAS = {"autoupdate": False, "share": "disabled", "permission": {
    "*": "allow", "shell": "deny", "read": "deny", "edit": "deny", "glob": "deny", "grep": "deny", "webfetch": "deny",
    "websearch": "deny", "skill": "deny", "subagent": "deny", "question": "deny", "external_directory": "deny",
    "doom_loop": "deny"}}


def _env_correr(modelo, cwd, proxy, sin_herramientas):
    if not sin_herramientas:
        return env_hijo(modelo=modelo, cwd=cwd, proxy=proxy)
    e = env_hijo(config=CONFIG_SIN_HERRAMIENTAS, modelo=modelo, cwd=None, proxy=proxy)  # cwd=None: sin permisos_cwd (allow)
    e["PWD"] = str(Path(cwd).resolve())
    e.pop("OLDPWD", None)
    return e


def correr(modelo, mensaje, cwd, adjunto, dlogs, silencio_s, limite, linea=None, paso=None, hay_parar=None,
           sesion=None, proxy=None, tools_base=0, cortar_en=None, sin_herramientas=False, adjuntos_extra=()):
    """Lanza `opencode run` con `modelo` y lo vigila. Devuelve dict: motivo (ok|cuota|402|no disponible|colgado|
    error|cobra|parado|plazo), detalle, texto, tokens, coste, pasos, tools, segundos.
    Corta (mata por PID exacto) ante: error del evento, texto de cuota en logs.txt, silencio de `silencio_s` s sin
    eventos, coste > 0, orden de parar o llegada del `limite` (epoch)."""
    tool_s = float(os.environ.get("OC_TOOL_S", 900))  # tope de silencio con una herramienta en marcha
    exigir(modelo)
    dlogs = Path(dlogs)
    dlogs.mkdir(parents=True, exist_ok=True)
    ev_ruta, log_ruta = dlogs / "eventos.jsonl", dlogs / "logs.txt"
    off_ev = ev_ruta.stat().st_size if ev_ruta.exists() else 0
    off_log = log_ruta.stat().st_size if log_ruta.exists() else 0
    base_bin = binario()
    mensaje, adjunto = _mensaje_en_argv(mensaje, adjunto, dlogs, base_bin[0].lower().endswith((".cmd", ".bat")))
    argv = base_bin + ["run", mensaje, "--format", "json", "--print-logs", "-m", modelo, "--title", f"oc-{modelo}"]
    if adjunto:
        argv += ["-f", str(Path(adjunto).resolve())]
    for extra in adjuntos_extra:
        argv += ["-f", str(extra)]
    if sesion:
        argv += ["-s", str(sesion)]
    if sin_herramientas or modelo in PROPIOS:
        # PROPIOS (google/nvidia): el servicio compartido de 2.2.5 no los enruta; con servidor propio sí (medido 23-11).
        # opencode 2.2.5 sin --standalone usa el servicio compartido y su config, no la del hijo: con servidor propio rige
        # CONFIG_SIN_HERRAMIENTAS (todo en deny: el modelo no recibe ninguna herramienta; el adjunto -f sí le llega)
        argv.append("--standalone")
    r = {"sesion": sesion, "motivo": None, "detalle": "", "aviso": "", "texto": "", "textos": [], "tokens": 0,
         "coste": 0.0, "pasos": 0, "tools": 0, "escritos": [], "leidos": []}
    previo = None  # instante (s) del evento anterior: duración de un paso sin state.time
    r["pasos_linea"] = 0  # pasos con línea en el progreso: cada herramienta terminada, o «respuesta» si el paso no usó ninguna
    inicio_paso, tools_paso = None, 0
    t0 = time.time()
    ultimo = t0
    with open(ev_ruta, "ab") as fe, open(log_ruta, "ab") as fl:
        proc = subprocess.Popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=fe, stderr=fl,
                                env=_env_correr(modelo, cwd, proxy, sin_herramientas), creationflags=CREATE_NO_WINDOW)
    r["pid"] = proc.pid
    salida = False
    hubo_ev = False  # algún evento JSON llegó
    log_ini = ""  # primeros logs (para la guarda de arranque)
    en_tool = False  # permiso evaluado y su tool_use aún sin llegar: no es un cuelgue del modelo

    def cortar(motivo, detalle=""):
        r["motivo"], r["detalle"] = motivo, detalle
        matar_arbol(proc.pid)

    while True:
        time.sleep(VIGILA_S)
        terminado = proc.poll() is not None  # leer una última vez tras la salida
        datos, off_ev = _leer_desde(ev_ruta, off_ev)
        for crudo in datos.decode("utf-8", "replace").splitlines():
            try:
                ev = json.loads(crudo)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            ultimo = time.time()
            hubo_ev = True
            en_tool = False
            ts_ev = ev.get("timestamp")
            if isinstance(ev.get("sessionID"), str) and ev["sessionID"]:
                r["sesion"] = ev["sessionID"]
            tipo = ev.get("type")
            p = ev.get("part") or {}
            if tipo == "step_start":
                inicio_paso = ts_ev / 1000 if isinstance(ts_ev, (int, float)) else time.time()
                tools_paso = 0
            if tipo == "tool_use":
                st = (p.get("state") or {}).get("status")
                if st in ("completed", "error"):
                    r["tools"] += 1
                    r["pasos_linea"] += 1
                    tools_paso += 1
                l = linea_paso(ev, tools_base + r["pasos_linea"], cwd, previo)
                w = ruta_escrita(ev, cwd)
                if w and w not in r["escritos"]:
                    r["escritos"].append(w)
                if str(p.get("tool", "")).lower() == "read" and st == "completed":
                    rd = ((p.get("state") or {}).get("input") or {})
                    rd = rd.get("filePath") or rd.get("file_path") or rd.get("path")
                    if rd and _relativo(rd, cwd) not in r["leidos"]:
                        r["leidos"].append(_relativo(rd, cwd))
                if l and linea:
                    linea(l)
                if cortar_en and not r["motivo"] and tools_base + r["pasos_linea"] >= cortar_en:
                    r["aviso"] = r["detalle"] = f"429 simulado tras {cortar_en} pasos: Please retry in {_ESPERA_SIM[0]}s"
                    r["simulado"] = True
                    cortar("cuota", r["detalle"])
            elif tipo == "text" and p.get("text"):
                r["texto"] = p["text"]
                r["textos"].append(p["text"])
            elif tipo == "step_finish":
                r["pasos"] += 1
                if tools_paso == 0:  # un paso sin herramienta (respuesta de texto) también es un paso
                    r["pasos_linea"] += 1
                    fin_s = ts_ev / 1000 if isinstance(ts_ev, (int, float)) else time.time()
                    if linea:
                        linea(f"paso {tools_base + r['pasos_linea']} · respuesta · "
                              f"{duracion_larga(max(0, fin_s - (inicio_paso if inicio_paso is not None else fin_s)))}")
                tools_paso = 0
                tk = p.get("tokens") or {}
                r["tokens"] += int(tk.get("total") or (tk.get("input", 0) + tk.get("output", 0)
                                                        + tk.get("reasoning", 0)))
                c = float(p.get("cost") or 0)
                r["coste"] += c
                if paso:
                    paso(r)
                if c > 0 and not r["motivo"] and modelo not in PROPIOS:
                    cortar("cobra", f"step_finish con cost={c}")
            elif tipo == "error" and not r["motivo"]:
                t, st = mensaje_error(ev)
                r["aviso"] = t[:600]
                cortar(clasificar(t, st, proxy=bool(proxy)), _corto(t, 120))
            if isinstance(ts_ev, (int, float)):
                previo = ts_ev / 1000
        if r["motivo"]:
            break
        datos, off_log = _leer_desde(log_ruta, off_log)
        if datos:
            txt = datos.decode("utf-8", "replace")
            if len(log_ini) < 20000:
                log_ini += txt
            if herramienta_empezada(txt):
                en_tool = True
            m, linea_aviso = aviso_en_log(txt, proxy=bool(proxy))
            if m:
                r["aviso"] = linea_aviso[:600]
                cortar(m, _corto(linea_aviso, 120) or "aviso en logs.txt")
                break
        if terminado:
            salida = True
            break
        if hay_parar and hay_parar():
            cortar("parado")
            break
        if time.time() > limite:
            cortar("plazo")
            break
        if time.time() - ultimo > (max(silencio_s, tool_s) if en_tool else silencio_s):
            cortar("colgado", f"{silencio_s:g} s sin eventos")
            break
    if proc.poll() is None:
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            pass
    if salida and not r["motivo"] and not hubo_ev:
        usado = modelo_arrancado(log_ini)
        if usado and usado.split("/")[-1].lower() not in modelo.lower():
            r["motivo"] = "arranque"
            r["detalle"] = f"opencode no arrancó con el modelo pedido ({modelo}): usó {usado}"
    if salida and not r["motivo"]:
        if proc.returncode not in (0, None):
            r["motivo"], r["detalle"] = "error", f"opencode salió con código {proc.returncode}"
        elif not r["texto"]:
            r["motivo"], r["detalle"] = "error", "terminó sin respuesta"
        else:
            r["motivo"] = "ok"
    r["segundos"] = time.time() - t0
    return r


# --- servidor de un trabajo

_MOTIVOS_LLANOS = {"cuota": "sin cuota", "402": "sin cuota", "no disponible": "no disponible ahora",
                   "colgado": "no respondió a tiempo", "clave caducada": "tiene la clave caducada"}
MENSAJE_CONTINUAR = ("Sigue con la tarea donde la dejaste: la conversación anterior se cortó por un fallo del modelo. "
                     "No empieces de cero ni repitas lo ya hecho; mira lo que ya existe y termina. Al acabar, resume "
                     "en 3 líneas qué archivos cambiaste y cómo lo comprobaste.")


def _llano_oc(modelo, motivo, detalle, quedan):
    """Texto de progreso para la pestaña, sin jerga interna (los motivos crudos siguen en `descartados`)."""
    que = _MOTIVOS_LLANOS.get(motivo, f"falló ({motivo})")
    return f"{modelo} {que}: pruebo otro modelo gratis · bajo a {modelo_corto(quedan[0])}" if quedan else f"{modelo} {que}"


def archivo_simular():
    """simular.json de la carpeta de trabajos (OC_HOME/trabajos o CONSOLA_OC_TRABAJOS): fallos provocados a propósito."""
    carpetas = [dir_trabajos()]
    if os.environ.get("CONSOLA_OC_TRABAJOS"):
        carpetas.append(Path(os.environ["CONSOLA_OC_TRABAJOS"]))
    for d in carpetas:
        if (d / "simular.json").is_file():
            return d / "simular.json"
    return None


def es_zen(modelo) -> bool:
    """Modelos de la cuenta gratis de opencode/Zen (opencode/*-free y big-pickle); nvidia/, google/… no cuentan."""
    return isinstance(modelo, str) and modelo.startswith("opencode/")


def zen_enfriado(ahora=None) -> bool:
    """True si hay un tope de Zen apuntado hace menos de ZEN_ENFRIAR_S (enfriado global, nada por modelo)."""
    ahora = time.time() if ahora is None else ahora
    try:
        return ahora - float(_leer_json(home() / "zen_tope.json").get("ts", 0)) < ZEN_ENFRIAR_S
    except (TypeError, ValueError):
        return False


def apuntar_zen_tope(ahora=None):
    _escribir_json(home() / "zen_tope.json", {"ts": time.time() if ahora is None else ahora,
                                              "hora": time.strftime("%Y-%m-%d %H:%M:%S")})


def borrar_zen_tope():
    try:
        (home() / "zen_tope.json").unlink()
    except OSError:
        pass


def _corto_largo(s, n):
    s = str(s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


class Servidor:
    def __init__(self, tid):
        self.dir = dir_trabajos() / tid
        self.ruta_estado = self.dir / "estado.json"
        self.est = _leer_json(self.ruta_estado)
        try:
            self.t_ini = time.mktime(time.strptime(self.est["inicio"], "%Y-%m-%d %H:%M:%S"))
        except (KeyError, TypeError, ValueError):
            self.t_ini = time.time()
        self.textos, self.escritos, self.n_tools, self.sim_usado = [], [], 0, set()
        self.pasos_hechos, self.leidos = [], []

    def linea_paso(self, l):
        """Escribe una línea de progreso de correr() y guarda los pasos para el final si todo cae."""
        if l.startswith("paso "):
            self.pasos_hechos.append(l)
        self.progreso(l)

    def guardar(self, **cambios):
        self.est.update(cambios)
        self.est["segundos"] = max(0, int(time.time() - self.t_ini))
        _escribir_json(self.ruta_estado, self.est)

    def progreso(self, lineas):
        if isinstance(lineas, str):
            lineas = [lineas]
        hora = time.strftime("%H:%M:%S")
        with open(self.dir / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            for l in lineas:
                f.write(f"{hora} {l.strip()}\n")

    def servir(self):
        consola = bool(self.est.get("consola"))
        if consola:  # lanzado por comun.lanzar_sobreviviente: sin redirección del padre, el log lo abrimos aquí
            log = open(self.dir / "servidor.log", "a", encoding="utf-8", buffering=1)
            sys.stdout = sys.stderr = log
        self.guardar(servidor_pid=os.getpid(), servidor_creado=creacion_proceso(os.getpid()), fase="arrancando")
        if consola:
            self.guardar(archivos_segun_motor=list(self.est.get("archivos_segun_motor") or []))
        final = "error"
        comun = antes = None
        try:
            if consola:
                comun = _comun()
                if not self._esperar_carpeta(comun):
                    final = "parado"
                    return
                antes, motivo = comun.instantanea_limitada(self.est["cwd"])
                if antes is None:  # carpeta enorme o el home: no se listan los cambios
                    aviso = comun.aviso_carpeta("opencode", motivo)
                    self.progreso(aviso)
                    self.guardar(aviso_carpeta=aviso)
            final = self._trabajar()
        except BaseException as e:  # noqa: BLE001  (el estado lo cuenta; nunca queda colgado)
            self.guardar(error=f"{type(e).__name__}: {e}")
            final = "error"
        finally:
            extra = {}
            if comun is not None:
                try:
                    if antes is not None:
                        despues, _ = comun.instantanea_limitada(self.est["cwd"])
                        extra["archivos_cambiados"] = comun.cambiados(antes, despues) if despues is not None else None
                    else:
                        extra["archivos_cambiados"] = None
                finally:
                    comun.soltar_carpeta(self.est["cwd"], self.est["id"])
            try:
                self.progreso(f"terminó en {duracion_larga(time.time() - self.t_ini)}")
            except OSError:
                pass
            self.guardar(estado=final, fase="fin", espera=None, fin=time.strftime("%Y-%m-%d %H:%M:%S"), **extra)

    def _esperar_carpeta(self, comun):
        """Espera el candado de la carpeta (mirando `parar`). True si la tomó; False si se paró esperando."""
        avisos = []

        def aviso(texto):
            if not avisos:
                avisos.append(texto)
                self.progreso(texto)
                self.guardar(fase="esperando")

        while True:
            if comun.esperar_carpeta(self.est["cwd"], "opencode", self.est["id"], os.getpid(), aviso,
                                     cada_s=0.5, max_s=2.0):
                if avisos:
                    self.guardar(fase="arrancando")
                return True
            if (self.dir / "parar").exists():
                self.guardar(aviso="parado mientras esperaba la carpeta")
                return False

    def _sin_modelo(self, desc, zen=False):
        """Todos los free cayeron: parado/sin modelo, UNA línea de aviso en estado.json y final.md con lo que llevaba hecho.
        Con `zen`: el tope gratis de opencode (ya se dijo en el progreso con otras palabras)."""
        motivos = "; ".join(f"{modelo_corto(k)}: {str(v).split(' (')[0]}" for k, v in desc.items())
        texto = AVISO_ZEN if zen else _corto("sin modelo gratis: " + (motivos or "todos enfriados por fallos recientes"), 300)
        self.est["aviso"] = texto
        self.est["sin_modelo"] = True
        if not zen:
            self.progreso(texto)
        partes = [texto, "", "Lo que llevaba hecho:"]
        if self.pasos_hechos:
            partes.append("Pasos hechos:")
            partes += ["- " + l for l in self.pasos_hechos[-15:]]
        if self.textos:
            partes += ["Último texto del modelo:", _corto_largo(self.textos[-1], 1200)]
        if not self.pasos_hechos and not self.textos:
            partes.append("(el modelo aún no había hecho ningún paso ni escrito nada)")
        partes.append("Archivos leídos: " + (", ".join(self.leidos) if self.leidos else "ninguno"))
        partes.append("Archivos cambiados: " + (", ".join(self.escritos) if self.escritos else "ninguno"))
        (self.dir / "final.md").write_text("\n".join(partes) + "\n", encoding="utf-8")
        return "parado"

    def _final(self, texto, modelo, segundos):
        pasos = self.est.get("pasos", 0)
        resumen = (f"---\nmodelo: {modelo_corto(modelo)} · {segundos:.0f} s · {pasos} {'paso' if pasos == 1 else 'pasos'} · "
                   f"{self.est.get('tokens', 0)} tokens · coste {self.est.get('coste', 0):g}")
        (self.dir / "final.md").write_text((texto.strip() + "\n\n" if texto.strip() else "") + resumen + "\n",
                                           encoding="utf-8")

    def _simular(self, m):
        """Intento simulado por simular.json (solo pruebas, sin llamar al modelo): {"cuota": id, "espera_s": 5} (el primer
        intento de ese modelo da 429), {"retirado": id} (410), {"todos": true} (todos los free dan cuota)."""
        ruta = archivo_simular()
        cfg = _leer_json(ruta) if ruta else {}
        if not isinstance(cfg, dict) or not cfg:
            return None

        def es(x):
            return isinstance(x, str) and x and (m == x or m.endswith("/" + x))

        espera = cfg.get("espera_s", 3)
        motivo = detalle = None
        if cfg.get("todos") and cfg.get("tras_pasos") and self.n_tools < int(cfg["tras_pasos"]):
            return None  # el modelo trabaja de verdad hasta tras_pasos pasos (ver _corte_sim)
        if cfg.get("todos"):
            motivo, detalle = "cuota", f"429 simulado (todos): Please retry in {espera}s"
        elif es(cfg.get("retirado")):
            motivo, detalle = "no disponible", "410 simulado: model retired"
        elif es(cfg.get("cuota")) and m not in self.sim_usado:
            self.sim_usado.add(m)
            motivo, detalle = "cuota", f"429 simulado: Quota exceeded. Please retry in {espera}s"
        if not motivo:
            return None
        self.progreso(f"simulado: {modelo_corto(m)} devolvió {detalle.split(' ')[0]}")
        return {"sesion": self.est.get("sesion"), "motivo": motivo, "detalle": detalle, "aviso": detalle, "texto": "",
                "textos": [], "tokens": 0, "coste": 0.0, "pasos": 0, "tools": 0, "pasos_linea": 0, "escritos": [], "segundos": 0.2,
                "simulado": True}

    def _ruta_estado_sim(self):
        """simulado_estado.json junto a simular.json (misma carpeta de trabajos); None si no hay simular.json."""
        ruta = archivo_simular()
        return ruta.parent / "simulado_estado.json" if ruta else None

    def _disponibles(self):
        """disponibles.json real + (mientras exista simular.json) el estado de lo simulado; al quitar simular.json deja de contar."""
        d = dict(leer_disponibles())
        ruta = self._ruta_estado_sim()
        if ruta:
            d.update(_leer_json(ruta))
        else:  # sin simular.json lo simulado caduca: no se arrastra a una simulación futura
            for c in (dir_trabajos(),):
                try:
                    (c / "simulado_estado.json").unlink()
                except OSError:
                    pass
        return d

    def _sondeo_zen(self, modelo) -> bool:
        """Un trabajo dentro del enfriado del tope de Zen: UN sondeo rápido (≤ ZEN_SONDEO_S s) por si ya repuso. True si
        responde (borra el enfriado); False si sigue el tope o no contesta a tiempo."""
        tmp = Path(tempfile.mkdtemp(prefix="oc_zen_"))
        try:
            r = correr(modelo, "Responde solo OK", tmp, None, tmp, ZEN_SONDEO_S, time.time() + ZEN_SONDEO_S)
        except SystemExit:
            return False
        finally:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        if r["motivo"] == "ok":
            borrar_zen_tope()
            self.progreso("sondeo: opencode ya repuso el uso gratis")
            return True
        if r["motivo"] == "cuota" and ZEN_TOPE.search((r.get("aviso") or "") + " " + r["detalle"]):
            apuntar_zen_tope()
        return False

    def _corte_sim(self):
        """tras_pasos de simular.json ({"todos": true, "tras_pasos": N}): pasos reales antes de que todo dé cuota."""
        ruta = archivo_simular()
        cfg = _leer_json(ruta) if ruta else {}
        if isinstance(cfg, dict) and cfg.get("todos") and cfg.get("tras_pasos") and self.n_tools < int(cfg["tras_pasos"]):
            _ESPERA_SIM[0] = cfg.get("espera_s", 3)
            return int(cfg["tras_pasos"])
        return None

    def _esperar_cuota(self, m, segundos, tipo):
        """Espera `segundos` con cuenta atrás legible cada OC_CUENTA_S (10) s en progreso.log. False si se pidió parar."""
        cada = float(os.environ.get("OC_CUENTA_S", 10))
        nombre = modelo_corto(m)
        t_ini = time.time()
        fin = t_ini + segundos
        self.guardar(espera={"modelo": m, "segundos": segundos, "motivo": tipo,
                             "hasta": time.strftime("%H:%M:%S", time.localtime(fin))})
        proximo = t_ini
        while True:
            ahora = time.time()
            if (self.dir / "parar").exists():
                self.guardar(espera=None, espera_cuota_s=int(round(self.est.get("espera_cuota_s", 0) + ahora - t_ini)))
                return False
            if ahora >= proximo:
                quedan = max(0, int(round(fin - ahora)))
                self.progreso(f"esperando: {nombre} pidió esperar {duracion_larga(segundos)} por {tipo} · "
                                 f"quedan {duracion_larga(quedan)}")
                proximo += cada
            if ahora >= fin:
                break
            time.sleep(min(0.25, max(0.01, fin - ahora)))
        self.guardar(espera=None, espera_cuota_s=int(round(self.est.get("espera_cuota_s", 0) + time.time() - t_ini)))
        return True

    def _trabajar(self):
        est = self.est
        t0 = time.time()
        limite = t0 + float(est.get("plazo_min", 40)) * 60
        pedido = est.get("modelo_pedido", "auto")
        consola = bool(est.get("consola"))
        desc = est.setdefault("descartados", {})
        est.setdefault("espera_cuota_s", 0)
        # O2: los enfriados van al final (con y sin --consola); los retirados siguen fuera
        resto = candidatos(cargar_lista(), self._disponibles(), enfriados_al_final=True)
        if pedido == "auto":
            cadena = resto
            if not cadena:
                return self._sin_modelo(desc)
        else:
            exigir(pedido)
            # O1: el fijado va primero; si falla, baja por la lista en su orden (sin él)
            cadena = [pedido] + [m for m in resto if m != pedido]
        silencio = float(os.environ.get("OC_SILENCIO_S", 90))
        tope_total = float(os.environ.get("OC_ESPERA_TOTAL_S", 300))
        tarea, adjunto = est["tarea"], est.get("adjunto")
        cambios = continuando = False
        con_proxy = bool(est.get("proxy"))  # cuota provocada por un proxy de prueba: no es real, no se apunta ni se espera
        self.guardar(fase="trabajando", cadena=list(cadena))
        zen_agotado = False
        zen_visto = pedido == "auto" or es_zen(pedido)  # un fijo que no es de Zen: el sondeo, si hace falta, al llegar a uno
        if not con_proxy and zen_visto and any(es_zen(x) for x in cadena) and zen_enfriado() and not archivo_simular():  # P8: la simulación va primero
            zen_agotado = not self._sondeo_zen(next(x for x in cadena if es_zen(x)))
            if zen_agotado and not any(not es_zen(x) for x in cadena):
                self.progreso("límite gratis de opencode alcanzado")
                return self._sin_modelo(desc, zen=True)
        for m in cadena:
            if not zen_visto and es_zen(m):
                zen_visto = True
                if not con_proxy and zen_enfriado() and not archivo_simular():
                    zen_agotado = not self._sondeo_zen(m)
            if zen_agotado and es_zen(m):
                continue
            self.progreso(f"modelo: {m}" if consola else f"[oc] modelo: {m}")
            self.guardar(modelo=m)
            espera_hecha = False
            while True:
                base = {"tokens": est.get("tokens", 0), "coste": est.get("coste", 0.0), "pasos": est.get("pasos", 0)}

                def paso(r, base=base):
                    self.guardar(tokens=base["tokens"] + r["tokens"], coste=base["coste"] + r["coste"],
                                 pasos=base["pasos"] + r["pasos"])

                sesion = est.get("sesion")
                seguir = bool(continuando and sesion)  # misma conversación tras un fallo: no se empieza de cero
                r = self._simular(m) or correr(
                    m, MENSAJE_CONTINUAR if seguir else armar_mensaje(tarea, cambios), est["cwd"],
                    None if seguir else adjunto, self.dir, silencio, limite, linea=self.linea_paso, paso=paso,
                    hay_parar=lambda: (self.dir / "parar").exists(), sesion=sesion, proxy=est.get("proxy"),
                    tools_base=self.n_tools, cortar_en=self._corte_sim())
                self.n_tools += r["pasos_linea"]
                if r.get("sesion") and r["sesion"] != est.get("sesion"):
                    self.guardar(sesion=r["sesion"])
                self.textos += [t for t in r.get("textos", []) if t.strip()]
                self.leidos += [x for x in r.get("leidos", []) if x not in self.leidos]
                nuevos = [w for w in r.get("escritos", []) if w not in self.escritos]
                self.escritos += nuevos
                if consola and nuevos:
                    previos = list(est.get("archivos_segun_motor") or [])
                    self.guardar(archivos_segun_motor=previos + [w for w in r["escritos"] if w not in previos])
                self.guardar(tokens=base["tokens"] + r["tokens"], coste=base["coste"] + r["coste"],
                             pasos=base["pasos"] + r["pasos"], hijo_pid=None)
                if r["motivo"] == "ok":
                    if not con_proxy:
                        apuntar_disponible(m, True, "ok", r["segundos"])
                    self._final(r["texto"], m, time.time() - t0)
                    return "hecho"
                if r["motivo"] in ("parado", "plazo"):
                    self._final(r["texto"] or "\n".join(_ultimas(self.dir / "progreso.log", 40)), m, time.time() - t0)
                    return r["motivo"]
                if r["tools"] or r.get("textos"):
                    continuando = True
                cambios = cambios or r["tools"] > 0
                if r["motivo"] == "cuota" and not espera_hecha and not con_proxy:
                    aviso_c = r.get("aviso") or r["detalle"]
                    seg = espera_aviso(aviso_c)
                    if seg is not None:
                        seg = int(min(seg, max(0, tope_total - est.get("espera_cuota_s", 0))))
                    if seg:
                        tipo = tipo_espera(aviso_c)
                        self.progreso(f"{modelo_corto(m)} dio {tipo}: espero {duracion_larga(seg)} y sigo con la misma conversación")
                        if not self._esperar_cuota(m, seg, tipo):
                            self._final(r["texto"] or "\n".join(_ultimas(self.dir / "progreso.log", 40)), m,
                                        time.time() - t0)
                            return "parado"
                        espera_hecha = True
                        self.progreso(f"reintento: {modelo_corto(m)} tras esperar {duracion_larga(seg)}")
                        continue
                break
            tope_zen = (es_zen(m) and r["motivo"] == "cuota" and not con_proxy and not r.get("simulado")
                        and ZEN_TOPE.search((r.get("aviso") or "") + " " + r["detalle"]))
            if tope_zen:  # un solo aviso basta: todos los free de opencode comparten el tope; nada por modelo
                apuntar_zen_tope()
                zen_agotado = True
                desc[m] = "límite gratis de opencode"
                self.progreso("límite gratis de opencode alcanzado")
                self.guardar(descartados=desc)
                if not any(not es_zen(x) for x in cadena):
                    return self._sin_modelo(desc, zen=True)
                continue
            if r.get("simulado"):  # P5/P7: lo simulado nunca toca lo real; vale solo mientras exista simular.json
                ruta_sim = self._ruta_estado_sim()
                if ruta_sim:
                    apuntar_disponible(m, False, r["motivo"], r["segundos"], ruta=ruta_sim)
            elif not con_proxy and r["motivo"] != "arranque":
                apuntar_disponible(m, False, r["motivo"], r["segundos"])
            if r["motivo"] == "arranque":  # fallo de invocación, no del modelo: ni se marca ni se baja por la cadena
                est["error"] = r["detalle"]
                self.progreso(f"{m}: {r['detalle']}" if consola else f"[oc] {r['detalle']}")
                return "error"
            if r["motivo"] == "cobra":
                est["error"] = f"cobra: {m} devolvió coste > 0 ({r['detalle']}); no se prueba otro modelo"
                self.progreso(f"{m} cobraría: lo descarto" if consola else f"[oc] {m} descartado: cobra")
                return "error"
            desc[m] = r["motivo"] + (f" ({r['detalle']})" if r["detalle"] else "")
            quedan = cadena[cadena.index(m) + 1:]  # O1: error, colgado, cuota, 402, no disponible o clave: baja al siguiente
            baja = f" · bajo a {quedan[0]}" if quedan else ""
            if r["motivo"] == "clave caducada":
                self.progreso(f"clave caducada: {modelo_corto(m)} ({_corto(r['detalle'], 80)}); sigo con otro modelo"
                              + (f" · bajo a {modelo_corto(quedan[0])}" if quedan else ""))
            else:
                self.progreso(_llano_oc(m, r["motivo"], r["detalle"], quedan)
                              if consola else f"[oc] {m} descartado: {desc[m]}{baja}")  # no prometer otro modelo si no queda
            self.guardar(descartados=desc)
        return self._sin_modelo(desc, zen=zen_agotado and all(v == "límite gratis de opencode" for v in desc.values()))


def _ultimas(ruta: Path, n):
    try:
        return ruta.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []


# --- órdenes

def _comun():
    """consola/comun.py (candado de carpeta, instantáneas, lanzador que sobrevive). Solo se carga con --consola."""
    ruta = str(RAIZ / "consola")
    if ruta not in sys.path:
        sys.path.insert(0, ruta)
    import comun
    return comun


def _con_nota(texto, cwd):
    """consola/nota_cli.py: añade la nota de herramientas cli-anything ya instaladas. Si el módulo no carga, sin nota."""
    try:
        ruta = str(RAIZ / "consola")
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
        import nota_cli
        return nota_cli.con_nota(texto, str(cwd))
    except Exception:  # noqa: BLE001
        return texto


def _excluir_free(cwd: Path):
    """.free/ fuera de git por .git/info/exclude (mismo mecanismo que fb.py). Nunca falla."""
    try:
        actual = cwd.resolve()
        while not (actual / ".git").is_dir():
            if actual.parent == actual:
                return
            actual = actual.parent
        info = actual / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        exclude = info / "exclude"
        contenido = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if ".free/" in contenido.splitlines() or ".free" in contenido.splitlines():
            return
        if contenido and not contenido.endswith("\n"):
            contenido += "\n"
        exclude.write_text(contenido + ".free/\n", encoding="utf-8")
    except Exception:  # noqa: BLE001
        return


_RESERVADOS = {"mensaje.md", "progreso.log", "eventos.jsonl", "logs.txt", "final.md", "estado.json", "servidor.log", "parar", "leido"}


def _nuevo_trabajo(a):
    """Valida, crea la carpeta del trabajo y lanza el servidor. Devuelve (id, carpeta)."""
    if not (a.archivo or a.texto):
        raise SystemExit("falta --archivo o --texto")
    if a.modelo != "auto":
        exigir(a.modelo)
    cwd = Path(a.cwd).resolve()
    if not cwd.is_dir():
        raise SystemExit(f"no existe la carpeta {cwd}")
    binario()  # falla aquí, con mensaje claro, si no hay opencode
    tid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    d = dir_trabajos() / tid
    d.mkdir(parents=True)
    if a.archivo:
        ruta = Path(a.archivo).resolve()
        if not ruta.is_file():
            raise SystemExit(f"no existe el archivo {ruta}")
        adjunto, tarea = str(ruta), MENSAJE_ADJUNTO
        try:
            contenido = ruta.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            contenido = None
        if contenido is not None:
            con = _con_nota(contenido, cwd)
            if con != contenido:  # el archivo del usuario no se toca: la nota va en la copia del driver
                copia = d / (("adjunto-" + ruta.name) if ruta.name in _RESERVADOS else ruta.name)
                copia.write_text(con, encoding="utf-8")
                adjunto = str(copia)
    else:
        texto = _con_nota(a.texto, cwd)
        if len(texto) > MENSAJE_LARGO or "\n" in texto or "\r" in texto:
            (d / "encargo.md").write_text(texto, encoding="utf-8")
            adjunto, tarea = str(d / "encargo.md"), MENSAJE_ADJUNTO
        else:
            adjunto, tarea = None, ("Tarea: " + texto) if texto.lstrip().startswith("-") else texto
    if (cwd / ".free").is_dir():
        _excluir_free(cwd)
    for nombre in ("progreso.log", "eventos.jsonl", "logs.txt", "final.md"):
        (d / nombre).write_text("", encoding="utf-8")
    _escribir_json(d / "estado.json", {
        "id": tid, "estado": "trabajando", "fase": "lanzado", "cwd": str(cwd), "tarea": tarea, "adjunto": adjunto,
        "modelo_pedido": a.modelo, "modelo": None, "descartados": {}, "plazo_min": a.plazo_min, "tokens": 0,
        "coste": 0.0, "pasos": 0, "espera_cuota_s": 0, "segundos": 0, "cadena": [],
        "inicio": time.strftime("%Y-%m-%d %H:%M:%S"),
        **({"consola": True, "sesion": a.sesion} if a.consola else {}),
        **({"proxy": a.proxy} if getattr(a, "proxy", None) else {})})
    if a.consola:
        argv = [sys.executable, str(Path(__file__).resolve()), "_servir", tid]
        if os.environ.get("OC_LANZAR_DIRECTO"):  # solo tests: el lanzador sobreviviente no pasa el entorno
            subprocess.Popen(argv, cwd=str(d), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, creationflags=FLAGS_SERVIDOR)
        else:
            _comun().lanzar_sobreviviente(argv, cwd=str(d))
        return tid, d
    log = open(d / "servidor.log", "w", encoding="utf-8")
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_servir", tid], cwd=str(d),
                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True,
                     creationflags=FLAGS_SERVIDOR)
    return tid, d


def cmd_lanzar(a):
    tid, _ = _nuevo_trabajo(a)
    print(tid)


def _dir_de(tid) -> Path:
    d = dir_trabajos() / tid
    if not (d / "estado.json").is_file():
        raise SystemExit(f"no existe el trabajo {tid}")
    return d


def _vigilar(d: Path, est):
    """Si el servidor murió sin cerrar el estado, lo marca como error (sin matar nada)."""
    if est.get("estado") in FINALES:
        return est
    pid = est.get("servidor_pid")
    lanzado = time.mktime(time.strptime(est["inicio"], "%Y-%m-%d %H:%M:%S"))
    if (pid and not pid_nuestro(pid, est["inicio"])) or (not pid and time.time() - lanzado > 90):
        time.sleep(1)
        est = _leer_json(d / "estado.json")
        if est.get("estado") not in FINALES:
            est.update(estado="error", error=((est.get("error") or "") +
                       " proceso perdido: el servidor murió sin cerrar el trabajo; no se mata ningún PID").strip())
            _escribir_json(d / "estado.json", est)
    return est


def _git_status(cwd):
    try:
        res = subprocess.run(["git", "status", "--short", "--", "."], cwd=str(cwd), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
        if res.returncode == 0:
            for l in res.stdout.decode("utf-8", "replace").splitlines()[:30]:
                print(l)
    except OSError:
        pass


def _esperar(d: Path, max_s):
    """Suelta el progreso nuevo hasta el final o `max_s`; imprime ESTADO y el resultado. Devuelve el estado."""
    marca = d / "leido"
    desde = int(marca.read_text() or 0) if marca.is_file() else 0
    fin = time.time() + max_s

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
    if estado not in FINALES:
        print(f"ID: {d.name}")
        print("ESTADO: trabajando")
        return estado
    print(f"ESTADO: {estado}")
    if estado == "hecho":
        print((d / "final.md").read_text(encoding="utf-8").rstrip())
        _git_status(est.get("cwd", "."))
    elif estado == "error":
        print(est.get("error", ""))
    elif estado == "parado" and est.get("aviso"):
        print(est["aviso"])
    return estado


def cmd_esperar(a):
    _esperar(_dir_de(a.id), a.max_s)


def cmd_hacer(a):
    tid, d = _nuevo_trabajo(a)
    _esperar(d, a.max_s)


def cmd_parar(a):
    d = _dir_de(a.id)
    (d / "parar").write_text("1")
    est = _leer_json(d / "estado.json")
    fin = time.time() + 20
    while time.time() < fin and est.get("estado") not in FINALES and pid_nuestro(est.get("servidor_pid"),
                                                                                 est.get("inicio")):
        time.sleep(0.5)
        est = _leer_json(d / "estado.json")
    if est.get("estado") not in FINALES:
        if pid_nuestro(est.get("servidor_pid"), est.get("inicio")):  # no cerró a tiempo: árbol del servidor
            matar_arbol(est["servidor_pid"])
            est.update(estado="parado", fase="fin", fin=time.strftime("%Y-%m-%d %H:%M:%S"))
        else:  # PID no confirmado: puede ser de otro proceso; no se mata nada
            est.update(estado="error", fase="fin",
                       error="proceso perdido: el servidor ya no existe; no se mata ningún PID")
        _escribir_json(d / "estado.json", est)
    cmd_estado(argparse.Namespace(id=a.id))


def leer_modo() -> dict:
    m = _leer_json(home() / "modo.json")
    return {"modo": m.get("modo", "off"), "modelo": m.get("modelo")} if m else {"modo": "off", "modelo": None}


def tabla_modelos():
    disp = leer_disponibles()
    filas = []
    for m, nota in cargar_lista():
        e = disp.get(m) or {}
        filas.append({"modelo": m, "nota": nota, "ok": e.get("ok"), "motivo": e.get("motivo"), "hora": e.get("hora")})
    return filas


def cmd_estado(a):
    if a.id:
        d = _dir_de(a.id)
        est = _vigilar(d, _leer_json(d / "estado.json"))
        corto = {k: est.get(k) for k in ("id", "estado", "fase", "modelo", "descartados", "tokens", "coste", "pasos",
                                         "inicio", "fin", "error", "aviso", "espera", "espera_cuota_s", "segundos", "cadena", "sesion")}
        corto["servidor_vivo"] = pid_nuestro(est.get("servidor_pid"), est.get("inicio"))
        print(json.dumps(corto, ensure_ascii=False))
        return
    trabajos = []
    if dir_trabajos().is_dir():
        for d in sorted(dir_trabajos().iterdir())[-5:]:
            est = _leer_json(d / "estado.json")
            trabajos.append({"id": d.name, "estado": est.get("estado"), "modelo": est.get("modelo")})
    print(json.dumps({**leer_modo(), "modelos": tabla_modelos(), "trabajos": trabajos}, ensure_ascii=False))


def cmd_modelos(a):
    print(json.dumps(tabla_modelos(), ensure_ascii=False, indent=1))


def cmd_probar(a):
    ids = a.modelo or [m for m, _ in cargar_lista()]
    for m in ids:
        exigir(m)
    if a.fondo:
        argv = [sys.executable, str(Path(__file__).resolve()), "probar"]
        for m in a.modelo or []:
            argv += ["--modelo", m]
        log = open(home() / "probar.log", "w", encoding="utf-8") if home().is_dir() else subprocess.DEVNULL
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True,
                         creationflags=FLAGS_SERVIDOR)
        print(f"probando {len(ids)} modelos en segundo plano (resultado en disponibles.json)")
        return
    for m in ids:
        tmp = Path(tempfile.mkdtemp(prefix="oc_probar_"))
        try:
            r = correr(m, "Responde solo OK", tmp, None, tmp, 45, time.time() + 150)
        except SystemExit as e:
            print(f"{m}: {e}")
            continue
        finally:
            pass
        if r["motivo"] != "arranque":
            apuntar_disponible(m, r["motivo"] == "ok", r["motivo"], r["segundos"])
        print(f"{m}: {r['motivo']} ({r['segundos']:.0f} s)" + (f" {r['detalle']}" if r["detalle"] else ""))
        shutil.rmtree(tmp, ignore_errors=True)
        if r["motivo"] == "cobra":
            print("cobra: no se prueban más modelos (regla de dinero)")
            break


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(prog="oc.py", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="orden", required=True)

    def encargo(s):
        s.add_argument("--cwd", required=True)
        g = s.add_mutually_exclusive_group(required=True)
        g.add_argument("--archivo")
        g.add_argument("--texto")
        s.add_argument("--modelo", default="auto")
        s.add_argument("--plazo-min", type=float, default=40)
        s.add_argument("--consola", action="store_true")
        s.add_argument("--sesion")
        s.add_argument("--proxy", help="solo pruebas: HTTPS_PROXY/HTTP_PROXY/ALL_PROXY para el opencode de este trabajo")

    encargo(sub.add_parser("lanzar"))
    s = sub.add_parser("hacer")
    encargo(s)
    s.add_argument("--max-s", type=float, default=540)
    s = sub.add_parser("esperar")
    s.add_argument("id")
    s.add_argument("--max-s", type=float, default=540)
    sub.add_parser("parar").add_argument("id")
    sub.add_parser("estado").add_argument("id", nargs="?")
    s = sub.add_parser("probar")
    s.add_argument("--modelo", action="append")
    s.add_argument("--fondo", action="store_true")
    sub.add_parser("modelos")
    sub.add_parser("_servir").add_argument("id")
    sub.add_parser("_refrescar")
    a = p.parse_args(argv)
    if a.orden == "_servir":
        Servidor(a.id).servir()
    elif a.orden == "_refrescar":
        try:
            refrescar_lista()
        finally:
            try:
                (home() / "refresco.lock").unlink()
            except OSError:
                pass
    else:
        {"lanzar": cmd_lanzar, "hacer": cmd_hacer, "esperar": cmd_esperar, "parar": cmd_parar, "estado": cmd_estado,
         "probar": cmd_probar, "modelos": cmd_modelos}[a.orden](a)


if __name__ == "__main__":
    main()
