#!/usr/bin/env python3
"""CLI de la consola lateral: una conversación por motor (opencode | freebuff) guardada en RAIZ/<motor>.json.

Órdenes (todas con --motor): enviar, seguir, estado, leer, nuevo, cerrar, cd, modelo.
Salida: JSON en una línea (leer: texto). Errores: {"ok": false, "error": ...} con rc 1.
Cada orden vuelve en segundos: lanzar delega en el driver (oc.py / fb.py), que sigue solo en segundo plano."""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun  # noqa: E402

RAIZ_PROYECTO = AQUI.parent
TERMINALES = ("hecho", "error", "parado", "plazo")
MOTORES = ("opencode", "freebuff")
LINEAS_PROGRESO_ESTADO = 20
TOPE_FINAL = 200_000  # caracteres: tope de seguridad de la respuesta; por debajo se da ENTERA
MAX_LEER = 30
TOPE_TOTAL_LEER = 1_000_000  # caracteres: tope del total de `leer`; si se pasa, caen las respuestas más viejas
LIMITE_CHAT = 128  # la línea del chat (Claude Code antepone «motor: ») queda en ~140 caracteres


class Fallo(Exception):
    def __init__(self, mensaje="", codigo=None):
        super().__init__(mensaje)
        self.codigo = codigo


ESPERA_CANDADO_S = 40
CANDADO_MAX_S = 120  # un candado más viejo se roba aunque su PID siga vivo (reutilizado)


@contextmanager
def candado(motor: str, espera: float = None):
    """Candado de archivo por motor (RAIZ/<motor>.lock, O_CREAT|O_EXCL). Espera corta; roba el de un PID muerto."""
    ruta = comun.RAIZ / f"{motor}.lock"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    espera = ESPERA_CANDADO_S if espera is None else espera
    limite = time.time() + espera
    while True:
        try:
            fd = os.open(str(ruta), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, str(os.getpid()).encode())
            finally:
                os.close(fd)
            break
        except FileExistsError:
            try:
                txt = ruta.read_text(encoding="utf-8").strip()
                pid = int(txt) if txt.isdigit() else 0
                edad = time.time() - ruta.stat().st_mtime
                viejo = edad > 5
            except (OSError, ValueError):
                time.sleep(0.05)
                continue
            if (pid and not comun.pid_vivo(pid)) or (not pid and viejo) or edad > CANDADO_MAX_S:  # PID muerto, sin PID, o PID reutilizado
                try:
                    if ruta.read_text(encoding="utf-8").strip() == txt:  # sigue siendo el mismo
                        ruta.unlink()
                except OSError:
                    pass
                continue
            if time.time() > limite:
                raise Fallo(f"{motor}: otra orden tiene el candado desde hace {espera:g} s")
            time.sleep(0.1)
    try:
        yield
    finally:
        try:
            if ruta.read_text(encoding="utf-8").strip() == str(os.getpid()):
                ruta.unlink()
        except OSError:
            pass


def numero_siguiente(est: dict) -> int:
    """n cuenta solo mensajes reales de la conversación actual: las notas no cuentan y un reinicio (nuevo, cd,
    sesión nueva en otra carpeta) lo devuelve a 1."""
    return max([m.get("n") or 0 for m in est["mensajes"]
                if m.get("estado") != "nota" and m.get("epoca", est["epoca"]) == est["epoca"]] + [0]) + 1


def driver(motor: str) -> str:
    if motor == "opencode":
        return os.environ.get("CONSOLA_OC_PY") or str(RAIZ_PROYECTO / "opencode" / "oc.py")
    return os.environ.get("CONSOLA_FB_PY") or str(RAIZ_PROYECTO / "freebuff" / "fb.py")


def trabajos(motor: str) -> Path:
    if motor == "opencode":
        return Path(os.environ.get("CONSOLA_OC_TRABAJOS") or Path.home() / ".opencode-mod" / "trabajos")
    return Path(os.environ.get("CONSOLA_FB_TRABAJOS") or Path.home() / ".freebuff" / "trabajos")


def ruta_estado(motor: str) -> Path:
    return comun.RAIZ / f"{motor}.json"


def cargar(motor: str) -> dict:
    est = comun.leer_json(ruta_estado(motor), None)
    if not isinstance(est, dict):
        est = {}
    est.setdefault("cwd", None)
    est.setdefault("sesion_cc", None)
    est.setdefault("cwd_cc", None)
    est.setdefault("sesion_motor", None)
    est.setdefault("modelo", None)
    est.setdefault("epoca", 0)
    est.setdefault("mensajes", [])
    return est


def guardar(motor: str, est: dict) -> None:
    comun.escribir_json(ruta_estado(motor), est)


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def permitido_opencode(nombre: str) -> bool:
    """Regla de 0 $ de oc.py (sin cambiarlo): -free, :free o big-pickle; si oc.py se deja importar, manda su lista."""
    if not isinstance(nombre, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]+", nombre):
        return False
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_oc_consola", str(RAIZ_PROYECTO / "opencode" / "oc.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return bool(mod.permitido(nombre))
    except Exception:
        return nombre.endswith(("-free", ":free")) or nombre == "opencode/big-pickle"


# --- trabajos

def leer_trabajo(motor: str, tid: str) -> dict:
    est = comun.leer_json(trabajos(motor) / tid / "estado.json", None)
    return est if isinstance(est, dict) else {}


def en_marcha(est_trabajo: dict) -> bool:
    return est_trabajo.get("estado", "trabajando") not in TERMINALES


def ultimo_con_trabajo(est: dict):
    for m in reversed(est["mensajes"]):
        if m.get("trabajo_id"):
            return m
    return None


def leer_texto(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


_CREACION = []


def creacion_proceso(pid):
    """Hora de creación (epoch) del proceso, con la función de oc.py importada sin tocarlo; None si no se puede."""
    if not _CREACION:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("_oc_creacion", str(RAIZ_PROYECTO / "opencode" / "oc.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _CREACION.append(mod.creacion_proceso)
        except Exception:
            _CREACION.append(None)
    try:
        return _CREACION[0](pid) if _CREACION[0] else None
    except Exception:
        return None


VENTANA_ARRANQUE_S = 600


def pid_es_del_trabajo(pid: int, t: dict) -> bool:
    """El PID vive y no lo ha reutilizado otro proceso: si el estado trae `servidor_creado` (epoch) debe coincidir;
    si no, el proceso no puede haber nacido mucho DESPUÉS del inicio del trabajo (el servidor nace al lanzar)."""
    if not comun.pid_vivo(pid):
        return False
    creado = creacion_proceso(pid)
    if creado is None:
        return True  # no se puede comprobar: se queda como estaba
    try:
        if t.get("servidor_creado") is not None:
            return abs(float(t["servidor_creado"]) - creado) <= 2
        t0 = time.mktime(time.strptime(t["inicio"], "%Y-%m-%d %H:%M:%S"))
    except (KeyError, TypeError, ValueError, OverflowError):
        return True
    return creado <= t0 + VENTANA_ARRANQUE_S


def servidor_muerto(t: dict) -> bool:
    """El trabajo no es final pero su servidor ya no vive (o a los 90 s del inicio aún no hay servidor_pid)."""
    pid = t.get("servidor_pid")
    if pid:
        return not pid_es_del_trabajo(int(pid), t)
    try:
        lanzado = time.mktime(time.strptime(t["inicio"], "%Y-%m-%d %H:%M:%S"))
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    return time.time() - lanzado > 90


def copiar_archivos(m: dict, t: dict) -> None:
    """Pasa al mensaje la lista de archivos del trabajo. `archivos_cambiados: null` = no se pudo listar: se queda
    en None (nunca un [] falso) con el motivo y lo que el propio motor dice que escribió."""
    if "archivos_cambiados" in t and t["archivos_cambiados"] is None:
        m["archivos_cambiados"] = None
        m["aviso_carpeta"] = str(t.get("aviso_carpeta") or "")
        m["archivos_segun_motor"] = [str(x) for x in (t.get("archivos_segun_motor") or [])]
    else:
        m["archivos_cambiados"] = list(t.get("archivos_cambiados") or [])
        m.pop("aviso_carpeta", None)
        m.pop("archivos_segun_motor", None)


def sincronizar(motor: str, est: dict) -> bool:
    """Pasa al mensaje lo que diga el estado.json de su trabajo. True si cambió algo."""
    cambio = False
    for m in est["mensajes"]:
        if not m.get("trabajo_id") or m.get("estado") in TERMINALES:
            continue
        t = leer_trabajo(motor, m["trabajo_id"])
        e = t.get("estado", "trabajando")
        if e not in TERMINALES and servidor_muerto(t):
            m["estado"] = "error"
            m["aviso"] = f"{motor}: el trabajo se cortó (el proceso ya no existe)"
            copiar_archivos(m, t)
            cambio = True
            continue
        if e in TERMINALES:
            m["estado"] = e
            copiar_archivos(m, t)
            if t.get("modelo"):
                m["modelo"] = t["modelo"]
            if t.get("aviso"):
                m["aviso"] = t["aviso"]
            if t.get("fin"):
                m["fin"] = t["fin"]
            if t.get("sesion") and m.get("epoca") == est["epoca"]:
                est["sesion_motor"] = t["sesion"]
                sc = t.get("sesion_cwd")
                if sc:
                    try:
                        ajena = comun.normalizar(m.get("cwd") or est["cwd"]) != sc
                    except (OSError, ValueError, TypeError):
                        ajena = False
                    if ajena:  # el chat elegido es de otro proyecto con el mismo nombre de carpeta
                        est["sesion_motor"] = None
            cambio = True
        elif m.get("estado") != e:
            m["estado"] = e
            cambio = True
    return cambio


def recortar(texto: str, n: int) -> str:
    lineas = texto.rstrip("\n").splitlines()
    if len(lineas) <= n:
        return "\n".join(lineas)
    return "\n".join(lineas[-n:])


def final_entero(d: Path) -> str:
    """La respuesta de final.md ENTERA. Solo un tope de seguridad (TOPE_FINAL caracteres) la corta, y entonces dice dónde está."""
    texto = leer_texto(d / "final.md")
    if len(texto) > TOPE_FINAL:
        texto = texto[:TOPE_FINAL].rstrip() + (f"\n… (respuesta cortada a {TOPE_FINAL} caracteres; "
                                              f"entera en {d / 'final.md'})")
    return texto


def formato_duracion(s) -> str:
    """73 -> «1 min 13 s»; 45 -> «45 s»; 3725 -> «1 h 2 min»."""
    s = int(round(float(s)))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{m} min {r} s" if r else f"{m} min"
    h, r = divmod(s, 3600)
    m = r // 60
    return f"{h} h {m} min" if m else f"{h} h"


def _epoch(txt):
    try:
        return time.mktime(time.strptime(str(txt), "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return None


def segundos_trabajo(t: dict):
    """Duración del trabajo: `segundos` si el motor la dejó; si no, fin - inicio; si sigue en marcha, ahora - inicio.
    None si no se puede saber (nunca un número inventado ni negativo)."""
    v = t.get("segundos")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return v
    ini = _epoch(t.get("inicio"))
    if ini is None:
        return None
    fin = _epoch(t.get("fin")) if t.get("estado", "trabajando") in TERMINALES else time.time()
    if fin is None or fin < ini:
        return None
    return fin - ini


def inicio_respuesta(texto: str, ancho: int) -> str:
    """Primera línea con texto de la respuesta (sin marcas de markdown ni la raya del pie), recortada con «…» a `ancho`."""
    for linea in (texto or "").splitlines():
        l = " ".join(linea.split())
        l = re.sub(r"^[#>*`\-\s]+", "", l).replace("**", "").strip()
        if not l or set(l) <= set("-=_*` "):
            continue
        if ancho <= 1:
            return ""
        return l if len(l) <= ancho else l[:ancho - 1].rstrip() + "…"
    return ""


def una_linea(txt) -> str:
    txt = (txt or "").strip()
    return txt.splitlines()[0].strip() if txt else ""


def linea_chat(motor: str, estado: str, aviso: str, error: str, segundos=None, final: str = "") -> str:
    """La línea que el mod escribe en el chat (Claude no la recibe)."""
    if estado == "hecho":
        cab = f"{motor} terminó" + (f" en {formato_duracion(segundos)}" if segundos is not None else "")
        cola = " · entera en la pestaña"
        ini = inicio_respuesta(final, LIMITE_CHAT - len(cab) - len(cola) - 3)
        s = f"{cab} · {ini}{cola}" if ini else f"{cab} · sin texto en la respuesta"
    elif estado == "parado":
        aviso = una_linea(aviso)
        s = f"{motor} paró: {aviso}" if aviso else f"{motor} paró"
    elif estado == "plazo":
        s = f"{motor} paró: plazo agotado"
    else:
        error = una_linea(error)
        s = f"{motor} falló: {error}" if error else f"{motor} falló"
    s = " ".join(s.split())
    if len(s) > LIMITE_CHAT:
        s = s[:LIMITE_CHAT - 1].rstrip() + "…"
    return s


def sin_novedad_s(d: Path):
    """Segundos desde que progreso.log cambió por última vez (None si no existe)."""
    try:
        return max(0, int(time.time() - (d / "progreso.log").stat().st_mtime))
    except OSError:
        return None


def mismo_dir(a, b):
    try:
        return comun.normalizar(a) == comun.normalizar(b)
    except (OSError, ValueError):
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def decidir_sesion_cc(est, cwd_cc, sesion_cc):
    """(carpeta, empieza_otra_conversacion) que corresponde a la sesión de Claude Code que llega.
    «Otra carpeta» se decide con la carpeta de Claude Code de la sesión anterior (est[cwd_cc]), no con la del motor,
    que /opencode cd puede haber movido. Sin cwd_cc previo (versión vieja) o sin sesión previa: toma la de Claude Code."""
    if est["sesion_cc"] == sesion_cc and est["cwd"]:
        return est["cwd"], False
    previa = est.get("cwd_cc")
    if est["cwd"] and est["sesion_cc"] is not None and previa:
        if mismo_dir(previa, cwd_cc):
            return est["cwd"], False
        return cwd_cc, True
    return cwd_cc, False


def aplicar_sesion_cc(est, cwd_cc, sesion_cc):
    """Pone al día carpeta y sesión de Claude Code (la regla de enviar y de estado). True si cambió algo."""
    if est["sesion_cc"] == sesion_cc and est["cwd"]:
        if est.get("cwd_cc"):
            return False
        est["cwd_cc"] = cwd_cc
        return True
    cwd, otra = decidir_sesion_cc(est, cwd_cc, sesion_cc)
    if otra:
        # sesión nueva de Claude Code en OTRA carpeta: la conversación del motor nació en la anterior, empieza otra (como cd)
        est["sesion_motor"] = None
        est["epoca"] += 1
        est["mensajes"].append({"n": None, "texto": f"carpeta cambiada a {cwd_cc}", "enviado": ahora(),
                                "estado": "nota", "archivos_cambiados": []})
    est["cwd"] = cwd
    est["cwd_cc"] = cwd_cc
    est["sesion_cc"] = sesion_cc
    return True


ESPERA_LECTURA_S = 3


def actualizar(motor: str, aplicar=None) -> dict:
    """Estado al día para seguir/estado/leer. Cualquier guardado va dentro del candado, recargando y sincronizando
    ahí dentro (nunca se guarda una copia leída fuera). Si el candado sigue ocupado, devuelve lo leído sin guardar."""
    try:
        with candado(motor, ESPERA_LECTURA_S):
            est = cargar(motor)
            cambio = sincronizar(motor, est)
            if aplicar:
                cambio = aplicar(est) or cambio
            cambio = drenar(motor, est) or cambio  # lo que estaba en cola y ya puede salir
            if cambio:
                guardar(motor, est)
            return est
    except Fallo:
        est = cargar(motor)
        sincronizar(motor, est)
        if aplicar:
            aplicar(est)
        return est


# --- cola FIFO por motor (F3): la orden que llega con el motor ocupado espera en est["mensajes"] con estado «en_cola»

def lanzar(motor: str, est: dict, texto: str, cwd: str) -> str:
    """Lanza el driver con la conversación de la pestaña y devuelve el id del trabajo."""
    cmd = [sys.executable, driver(motor), "lanzar", "--consola", "--cwd", cwd, "--texto", texto]
    if est["sesion_motor"]:
        cmd += ["--sesion" if motor == "opencode" else "--continuar", str(est["sesion_motor"])]
    if est["modelo"]:
        cmd += ["--modelo", est["modelo"]]
    proxy = os.environ.get("CONSOLA_PROXY_MOTOR", "").strip()  # solo pruebas: llega SOLO al proceso del motor
    if proxy:
        cmd += ["--proxy", proxy]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=25, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Fallo(f"{motor}: el driver no respondió en 25 s")
    lineas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    if r.returncode != 0 or not lineas:
        detalle = (r.stderr.strip() or r.stdout.strip() or f"rc={r.returncode}").splitlines()[-1][:300]
        raise Fallo(f"{motor}: no se pudo lanzar: {detalle}")
    return lineas[-1]


def en_cola(est: dict) -> list:
    return [m for m in est["mensajes"] if m.get("estado") == "en_cola"]


def drenar(motor: str, est: dict) -> bool:
    """Si el motor está libre, manda el primero de la cola (y solo ese), en la misma conversación. Solo dentro del candado.
    True si cambió algo. Un mensaje que no se puede lanzar queda en «error» con su motivo y se sigue con el siguiente."""
    cambio = False
    while True:
        ult = ultimo_con_trabajo(est)
        if ult and ult.get("estado") not in TERMINALES:
            return cambio
        cola = en_cola(est)
        if not cola:
            return cambio
        m = cola[0]
        cwd = m.get("cwd") or est["cwd"]
        try:
            if not cwd or not Path(cwd).is_dir():
                raise Fallo(f"no existe la carpeta {cwd}")
            tid = lanzar(motor, est, m["texto"], cwd)
        except Fallo as f:
            m["estado"] = "error"
            m["aviso"] = str(f)
            cambio = True
            continue
        m["trabajo_id"] = tid
        m["estado"] = "trabajando"
        m["enviado"] = ahora()
        m["cwd"] = cwd
        return True


def vaciar_cola(est: dict) -> int:
    """Quita de la conversación lo que seguía en cola (nunca se mandó). Devuelve cuántos eran."""
    k = len(en_cola(est))
    if k:
        est["mensajes"] = [m for m in est["mensajes"] if m.get("estado") != "en_cola"]
    return k


# --- órdenes

def cmd_enviar(a, motor):
    if not a.texto or not a.cwd_cc or not a.sesion_cc:
        raise Fallo("enviar necesita --texto, --cwd-cc y --sesion-cc")
    est = cargar(motor)
    # la carpeta que se usará, calculada igual que aplicar_sesion_cc; se valida antes de guardar nada
    efectiva = decidir_sesion_cc(est, a.cwd_cc, a.sesion_cc)[0]
    if not Path(efectiva).is_dir():
        raise Fallo(f"no existe la carpeta {efectiva}")
    sincronizar(motor, est)
    aplicar_sesion_cc(est, a.cwd_cc, a.sesion_cc)
    drenar(motor, est)  # si lo anterior ya acabó, lo que esperaba sale primero (FIFO)
    guardar(motor, est)  # recuerda sesion_cc/cwd y lo sincronizado aunque luego falle
    ult = ultimo_con_trabajo(est)
    cwd = est["cwd"]
    if (ult and ult.get("estado") not in TERMINALES) or en_cola(est):
        # motor ocupado: la orden espera su turno y se manda sola cuando acabe la anterior
        n = numero_siguiente(est)
        est["mensajes"].append({"n": n, "texto": a.texto, "enviado": ahora(), "cwd": cwd, "estado": "en_cola",
                                "archivos_cambiados": [], "epoca": est["epoca"]})
        guardar(motor, est)
        return {"ok": True, "en_cola": True, "n": n, "posicion": len(en_cola(est))}
    tid = lanzar(motor, est, a.texto, cwd)
    n = numero_siguiente(est)
    est["mensajes"].append({"n": n, "texto": a.texto, "trabajo_id": tid, "enviado": ahora(), "cwd": cwd,
                            "estado": "trabajando", "archivos_cambiados": [], "epoca": est["epoca"]})
    guardar(motor, est)
    return {"ok": True, "trabajo_id": tid, "n": n}


def cmd_seguir(a, motor):
    est = cargar(motor)
    m = ultimo_con_trabajo(est)
    if not m:
        raise Fallo("no hay ningún mensaje enviado")
    tid = m["trabajo_id"]
    d = trabajos(motor) / tid
    t = leer_trabajo(motor, tid)
    estado = t.get("estado", "trabajando")
    terminado = estado in TERMINALES
    desde = max(0, int(a.desde or 0))
    try:
        with open(d / "progreso.log", "rb") as f:
            f.seek(desde)
            datos = f.read()
    except OSError:
        datos = b""
    if datos and not terminado and not datos.endswith(b"\n"):
        corte = datos.rfind(b"\n")
        datos = datos[:corte + 1] if corte >= 0 else b""
    salida = {"trabajo_id": tid, "estado": estado, "fase": t.get("fase"),
              "progreso": datos.decode("utf-8", errors="replace"), "desde": desde + len(datos),
              "terminado": terminado, "archivos_cambiados": list(t.get("archivos_cambiados") or []),
              "aviso": t.get("aviso"), "modelo": t.get("modelo")}
    no_listable = "archivos_cambiados" in t and t["archivos_cambiados"] is None
    if no_listable:
        salida["aviso_carpeta"] = t.get("aviso_carpeta")
        salida["archivos_segun_motor"] = list(t.get("archivos_segun_motor") or [])
    seg = segundos_trabajo(t)
    salida["segundos"] = None if seg is None else (int(seg) if float(seg).is_integer() else round(seg, 1))
    if t.get("espera_cuota_s") is not None:
        salida["espera_cuota_s"] = t["espera_cuota_s"]
    if terminado:
        salida["final"] = final_entero(d)
        salida["linea_chat"] = linea_chat(motor, estado, t.get("aviso") or "", t.get("error") or "", seg, salida["final"])
        est2 = actualizar(motor)  # aquí sale el siguiente de la cola, si lo hay
        sig = ultimo_con_trabajo(est2)
        if sig and sig["trabajo_id"] != tid and sig.get("estado") not in TERMINALES:
            salida["siguiente"] = sig["trabajo_id"]
    else:
        salida["sin_novedad_s"] = sin_novedad_s(d)
    return salida


def cmd_estado(a, motor):
    aplicar = None
    if a.cwd_cc and a.sesion_cc:
        aplicar = lambda e: aplicar_sesion_cc(e, a.cwd_cc, a.sesion_cc)  # noqa: E731
    est = actualizar(motor, aplicar)
    msgs = []
    for m in est["mensajes"]:
        item = {"n": m.get("n"), "texto": m.get("texto"), "estado": m.get("estado"),
                "archivos_cambiados": m.get("archivos_cambiados") or []}
        if m.get("archivos_cambiados") is None and "aviso_carpeta" in m:
            item["aviso_carpeta"] = m["aviso_carpeta"]  # no se pudo listar la carpeta
            item["archivos_segun_motor"] = m.get("archivos_segun_motor") or []  # según el motor
        if m.get("estado") != "nota":
            item["cwd"] = m.get("cwd") or est["cwd"]
        if m.get("trabajo_id"):
            d = trabajos(motor) / m["trabajo_id"]
            t = leer_trabajo(motor, m["trabajo_id"])
            item["trabajo_id"] = m["trabajo_id"]
            item["fase"] = t.get("fase")
            item["modelo"] = t.get("modelo") or m.get("modelo")
            item["aviso"] = t.get("aviso") or m.get("aviso")
            item["final"] = final_entero(d)
            seg = segundos_trabajo(t)
            item["segundos"] = None if seg is None else int(seg)
            if t.get("espera_cuota_s") is not None:
                item["espera_cuota_s"] = t["espera_cuota_s"]
            if m.get("estado") not in TERMINALES:
                item["sin_novedad_s"] = sin_novedad_s(d)
            if m.get("estado") not in TERMINALES:
                item["progreso"] = recortar(leer_texto(d / "progreso.log"), LINEAS_PROGRESO_ESTADO)
        if not m.get("trabajo_id") and m.get("aviso"):
            item["aviso"] = m["aviso"]
        msgs.append(item)
    ult = ultimo_con_trabajo(est)
    activo = bool(ult and ult.get("estado") not in TERMINALES) or bool(en_cola(est))
    return {"ok": True, "motor": motor, "cwd": est["cwd"], "modelo": est["modelo"],
            "activo": activo, "mensajes": msgs}


def cmd_leer(a, motor):
    est = actualizar(motor)
    k = a.ultimos if a.ultimos else MAX_LEER
    k = max(1, min(k, MAX_LEER))
    todos = est["mensajes"]
    if not todos:
        return f"{motor}: sin mensajes en esta conversación."
    salida = [f"{motor}: {len(todos)} mensaje(s) en la conversación; se muestran los últimos {min(k, len(todos))}."]
    bloques = []  # (inicio, fin) de cada mensaje dentro de `salida`
    for m in todos[-k:]:
        ini = len(salida)
        if not m.get("trabajo_id"):
            if m.get("estado") == "en_cola":
                salida.append(f"[{m.get('n')}] tú: {m.get('texto')}")
                salida.append("  estado: en cola (se manda sola cuando acabe el mensaje anterior)")
            elif m.get("estado") == "error":
                salida.append(f"[{m.get('n')}] tú: {m.get('texto')}")
                salida.append(f"  estado: error · {m.get('aviso') or 'no se pudo lanzar'}")
            else:
                salida.append(f"nota: {m.get('texto')}")
            bloques.append((ini, len(salida)))
            continue
        d = trabajos(motor) / m["trabajo_id"]
        t = leer_trabajo(motor, m["trabajo_id"])
        modelo = t.get("modelo") or m.get("modelo") or "?"
        arch = m.get("archivos_cambiados")
        if arch is None and "aviso_carpeta" not in m:
            arch = list(t.get("archivos_cambiados") or [])  # mensaje aún sin sincronizar
        salida.append(f"[{m.get('n')}] tú: {m.get('texto')}")
        seg = segundos_trabajo(t)
        tiempo = f" · duración: {formato_duracion(seg)}" if seg is not None else ""
        salida.append(f"  estado: {m.get('estado')} · modelo: {modelo}{tiempo} · carpeta: {m.get('cwd') or est['cwd']}")
        if m.get("aviso"):
            salida.append(f"  aviso: {m['aviso']}")
        if arch is None:
            motivo = m.get("aviso_carpeta") or "motivo desconocido"
            segun = m.get("archivos_segun_motor") or []
            salida.append(f"  archivos cambiados: no se pudo listar ({motivo}); (según el motor): " +
                          (", ".join(segun) if segun else "ninguno declarado"))
        else:
            salida.append("  archivos cambiados: " + (", ".join(arch) if arch else "ninguno"))
        final = final_entero(d).rstrip("\n").splitlines()
        if final:
            salida.append("  respuesta:")
            salida.extend("    " + l for l in final)
        elif m.get("estado") in TERMINALES:
            salida.append("  respuesta: (vacía)")
        else:
            salida.append("  respuesta: (aún trabajando)")
        bloques.append((ini, len(salida)))
    peso = sum(len(l) + 1 for l in salida)
    fuera = 0
    while peso > TOPE_TOTAL_LEER and len(bloques) > 1:
        a0, b0 = bloques.pop(0)
        peso -= sum(len(l) + 1 for l in salida[a0:b0])
        for i in range(a0, b0):
            salida[i] = None
        fuera += 1
    if fuera:
        salida = [l for l in salida if l is not None]
        salida.insert(1, f"(aviso: el total pasaba de {TOPE_TOTAL_LEER} caracteres; quedan fuera las {fuera} respuesta(s) más vieja(s) de las pedidas; pide menos con ultimos)")
    total, segun, sin_listar = [], [], 0
    for m in todos:
        for f in m.get("archivos_cambiados") or []:
            if f not in total:
                total.append(f)
        if m.get("archivos_cambiados") is None and "aviso_carpeta" in m:
            sin_listar += 1
            for f in m.get("archivos_segun_motor") or []:
                if f not in segun and f not in total:
                    segun.append(f)
    segun = [f for f in segun if f not in total]
    linea = f"Archivos cambiados por {motor} en esta conversación ({len(total) + len(segun)}): "
    partes = []
    if total:
        partes.append(", ".join(total))
    if segun:
        partes.append("(según el motor) " + ", ".join(segun))
    if not partes:
        partes.append("ninguno listado" if sin_listar else "ninguno")
    linea += "; ".join(partes)
    if sin_listar:
        linea += f" · no pude listar la carpeta en {sin_listar} mensaje(s)"
    salida.append(linea)
    return "\n".join(salida)


def cmd_nuevo(a, motor):
    est = cargar(motor)
    sincronizar(motor, est)
    ult = ultimo_con_trabajo(est)
    sigue = bool(ult) and ult.get("estado", "trabajando") not in TERMINALES
    en_espera = len(en_cola(est))
    est["mensajes"] = []
    est["sesion_motor"] = None
    est["epoca"] += 1
    guardar(motor, est)
    if sigue:
        return {"ok": True, "cola_vaciada": en_espera,
                "aviso": "El mensaje que estaba en marcha acabará en su carpeta, "
                         "pero su respuesta ya no saldrá en la pestaña."}
    return {"ok": True}


ESPERA_CARPETA = "está trabajando en esta carpeta"


def cancelar_esperas(motor: str, est: dict) -> list:
    """Pide `parar` a los trabajos que aún esperan la carpeta (no han empezado: no hay nada que perder). Uno que ya
    trabaja, o que espera por cuota, sigue hasta el final."""
    cancelados = []
    for m in est["mensajes"]:
        tid = m.get("trabajo_id")
        if not tid or m.get("estado") in TERMINALES:
            continue
        d = trabajos(motor) / tid
        t = leer_trabajo(motor, tid)
        if t.get("estado", "trabajando") in TERMINALES or t.get("fase") != "esperando":
            continue
        if ESPERA_CARPETA in leer_texto(d / "progreso.log"):
            try:
                (d / "parar").write_text("1", encoding="utf-8")
                cancelados.append(tid)
            except OSError:
                pass
    return cancelados


def cmd_cerrar(a, motor):
    # No para un trabajo que ya trabaja (acaba aunque cierres la pestaña); vacía la cola y cancela lo que sigue
    # esperando la carpeta sin haber empezado.
    est = cargar(motor)
    k = vaciar_cola(est)
    cancelados = cancelar_esperas(motor, est)
    res = {"ok": True, "cerrado": False}
    if k:
        guardar(motor, est)
        res["cola_vaciada"] = k
    if cancelados:
        res["cancelado"] = cancelados
    return res


def cmd_cd(a, motor):
    if not a.ruta:
        raise Fallo("cd necesita --ruta")
    est = cargar(motor)
    p = Path(a.ruta).expanduser()
    if not p.is_absolute() and est.get("cwd"):
        p = Path(est["cwd"]) / p  # relativa a la carpeta de la pestaña, no a la del proceso
    if not p.is_dir():
        raise Fallo(f"no existe la carpeta {a.ruta}")
    ruta = str(p.resolve())
    vaciar_cola(est)  # lo que esperaba era para la carpeta anterior
    est["cwd"] = ruta
    est["sesion_motor"] = None
    est["epoca"] += 1
    est["mensajes"].append({"n": None, "texto": f"carpeta cambiada a {ruta}", "enviado": ahora(),
                            "estado": "nota", "archivos_cambiados": []})
    guardar(motor, est)
    return {"ok": True, "cwd": ruta}


def modelos_freebuff() -> set:
    """Nombres conocidos de freebuff: MODELOS_0H, ESCALERA y los catálogos que fb.py guarda en los estado.json."""
    nombres = {"Nemotron 3.5 Lightning", "GLM 5.3 Flash", "DeepSeek V4.1 Flash", "Glyph Cluster",
               "MiMo v2.6 Flash Fast", "Solar Pro 4", "MiMo v2.6 Flash Slow"}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_fb_consola", str(RAIZ_PROYECTO / "freebuff" / "fb.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        nombres |= set(mod.MODELOS_0H) | set(mod.ESCALERA)
    except Exception:
        pass
    try:
        dirs = sorted((d for d in trabajos("freebuff").iterdir() if d.is_dir()), key=lambda d: d.name)[-30:]
    except OSError:
        dirs = []
    for d in dirs:
        cat = leer_trabajo("freebuff", d.name).get("catalogo")
        if isinstance(cat, dict):
            nombres |= {k for k in cat if isinstance(k, str)}
    return nombres


def es_un_token_con_barra(nombre: str) -> bool:
    return "/" in nombre and not any(c.isspace() for c in nombre)


def cmd_modelo(a, motor):
    nombre = (a.nombre or "").strip()
    if not nombre:
        raise Fallo("modelo necesita --nombre")
    if nombre.lower() == "auto":
        nombre = None
    elif motor == "opencode" and not permitido_opencode(nombre):
        codigo = "fuera_lista" if es_un_token_con_barra(nombre) else "no_es_modelo"
        raise Fallo(f"modelo «{nombre}» fuera de la lista blanca (solo modelos de 0 $)", codigo)
    elif motor == "freebuff":
        conocidos = modelos_freebuff()
        if nombre not in conocidos:
            canon = next((k for k in sorted(conocidos) if k.lower() == nombre.lower()), None)
            if canon is None:
                if es_un_token_con_barra(nombre):
                    return {"ok": False, "codigo": "fuera_lista",
                            "error": f"modelo «{nombre}» fuera de la lista de freebuff (solo modelos de 0 $)"}
                return {"ok": False, "codigo": "no_es_modelo", "error": "no es un modelo de freebuff"}
            nombre = canon
    est = cargar(motor)
    est["modelo"] = nombre
    guardar(motor, est)
    return {"ok": True, "modelo": nombre}


ORDENES = {"enviar": cmd_enviar, "seguir": cmd_seguir, "estado": cmd_estado, "leer": cmd_leer,
           "nuevo": cmd_nuevo, "cerrar": cmd_cerrar, "cd": cmd_cd, "modelo": cmd_modelo}


class Parser(argparse.ArgumentParser):
    def error(self, mensaje):
        raise Fallo(mensaje)


def salir(res):
    txt = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
    sys.stdout.buffer.write((txt + "\n").encode("utf-8"))
    sys.stdout.flush()


def main(argv=None):
    p = Parser(prog="consola.py")
    p.add_argument("orden", choices=sorted(ORDENES))
    p.add_argument("--motor", required=True, choices=MOTORES)
    p.add_argument("--texto")
    p.add_argument("--cwd-cc")
    p.add_argument("--sesion-cc")
    p.add_argument("--desde", type=int, default=0)
    p.add_argument("--ultimos", type=int, default=0)
    p.add_argument("--ruta")
    p.add_argument("--nombre")
    try:
        a = p.parse_args(argv)
        if a.orden in ("enviar", "nuevo", "cd", "modelo", "cerrar"):  # seguir/estado/leer toman el candado solo para guardar
            with candado(a.motor):
                res = ORDENES[a.orden](a, a.motor)
        else:
            res = ORDENES[a.orden](a, a.motor)
    except Fallo as e:
        r = {"ok": False, "error": str(e)}
        if e.codigo:
            r["codigo"] = e.codigo
        salir(r)
        return 1
    except Exception as e:  # nunca un traceback al mod
        salir({"ok": False, "error": f"{type(e).__name__}: {e}"})
        return 1
    salir(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
