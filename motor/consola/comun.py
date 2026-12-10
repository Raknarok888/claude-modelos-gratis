import base64
import os
import sys
import json
import hashlib
import time
import threading
import contextlib
from pathlib import Path
import subprocess

RAIZ = Path(os.environ.get("CONSOLA_LATERAL_RAIZ", Path.home() / ".consola-lateral"))

def normalizar(ruta: str | Path) -> str:
    p = Path(ruta).resolve()
    s = str(p).replace("\\", "/")
    if sys.platform == "win32":
        s = s.lower()
    return s

def escribir_json(ruta: str | Path, datos: dict | list) -> None:
    p = Path(ruta)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

def leer_json(ruta: str | Path, defecto=None):
    p = Path(ruta)
    if not p.exists():
        return defecto
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto

def pid_vivo(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        handle = k.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return k.GetLastError() == 5  # ACCESS_DENIED: existe pero no es nuestro
        try:
            codigo = ctypes.c_ulong()
            if not k.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(codigo)):
                return False
            return codigo.value == 259  # STILL_ACTIVE
        finally:
            k.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False

_LIMPIEZA = threading.Lock()  # entre hilos del mismo proceso; entre procesos vale la relectura de abajo

def _ruta_candado(cwd: str | Path) -> Path:
    norm = normalizar(cwd)
    h = hashlib.sha1(norm.encode("utf-8")).hexdigest()
    return RAIZ / "carpetas" / f"{h}.json"

def quien_ocupa(cwd: str | Path) -> dict | None:
    path_c = _ruta_candado(cwd)
    datos = leer_json(path_c, None)
    if not datos or not isinstance(datos, dict):
        return None
    pid = datos.get("pid")
    if pid and pid_vivo(pid):
        return datos
    return None

@contextlib.contextmanager
def _limpieza_archivo(path_c: Path, espera_s: float = 10.0):
    """Candado de limpieza ENTRE PROCESOS: archivo creado con O_CREAT|O_EXCL junto al candado de la carpeta.
    Un dueno muerto o mas viejo de 10 s se retira. Mientras se tiene, nadie mas borra ni enlaza ese candado."""
    ruta = path_c.with_suffix(".limpieza")
    fin = time.monotonic() + espera_s
    while True:
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):  # Windows: PermissionError mientras otro lo lee o lo borra
            try:
                pid_d = (ruta.read_text(encoding="utf-8").strip() or "0")
                viejo = time.time() - ruta.stat().st_mtime > 10.0
                if (pid_d.isdigit() and int(pid_d) > 0 and not pid_vivo(int(pid_d))) or viejo:
                    ruta.unlink()
                    continue
            except (OSError, ValueError):
                pass
            if time.monotonic() > fin:
                raise RuntimeError(f"no pude tomar el candado de limpieza {ruta}")
            time.sleep(0.005)
    try:
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        with _LIMPIEZA:
            yield
    finally:
        for _ in range(400):  # en Windows el borrado falla mientras un vecino lo lee: se reintenta
            try:
                ruta.unlink()
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.005)


def tomar_carpeta(cwd: str | Path, motor: str, trabajo_id: str, pid: int) -> dict | None:
    """None = la carpeta es tuya; dict = quien la ocupa. Creacion atomica con contenido completo.
    Retirar un candado muerto y enlazar el propio va bajo un candado de limpieza entre procesos; ademas, tras
    enlazar se relee y solo se es dueno si el trabajo_id guardado es el propio."""
    path_c = _ruta_candado(cwd)
    path_c.parent.mkdir(parents=True, exist_ok=True)
    info = {"motor": motor, "trabajo_id": trabajo_id, "pid": pid,
            "cwd": str(cwd), "desde": time.time()}
    tmp = path_c.with_suffix(f".tmp.{os.getpid()}.{time.time_ns()}")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False)
    try:
        for _ in range(50):
            with _limpieza_archivo(path_c):
                dueno = quien_ocupa(cwd)
                if dueno:
                    return None if dueno.get("trabajo_id") == trabajo_id else dueno
                actual = leer_json(path_c, None)
                if path_c.exists() and (not isinstance(actual, dict) or not pid_vivo(actual.get("pid"))):
                    try:
                        path_c.unlink()
                    except FileNotFoundError:
                        pass
                try:
                    os.link(tmp, path_c)  # atomico: falla si otro lo creo antes
                except FileExistsError:
                    continue
                guardado = leer_json(path_c, None)
                if isinstance(guardado, dict) and guardado.get("trabajo_id") == trabajo_id:
                    return None
                # otro proceso lo piso: no es tuyo; se reintenta
        raise RuntimeError(f"no pude tomar la carpeta {cwd}: candado en disputa")
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass

def soltar_carpeta(cwd: str | Path, trabajo_id: str) -> None:
    path_c = _ruta_candado(cwd)
    datos = leer_json(path_c, None)
    if isinstance(datos, dict) and datos.get("trabajo_id") == trabajo_id:
        try:
            path_c.unlink()
        except FileNotFoundError:
            pass

def esperar_carpeta(cwd: str | Path, motor: str, trabajo_id: str, pid: int, aviso, cada_s: float = 2.0, max_s: float | None = None) -> bool:
    inicio = time.time()
    avisado = False
    while True:
        dueno = tomar_carpeta(cwd, motor, trabajo_id, pid)
        if dueno is None:
            return True

        if not avisado:
            avisado = True
            m = dueno.get("motor", "otro motor")
            aviso(f"carpeta ocupada: {m} está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela")

        if max_s is not None and (time.time() - inicio) >= max_s:
            return False

        time.sleep(cada_s)

PODAR = frozenset({"appdata", ".git", "node_modules", "__pycache__", ".venv", "venv", ".cache", ".npm",
                   ".cargo", ".rustup", "site-packages", ".gradle", ".m2", "$recycle.bin"})
CACHES_PUNTO = frozenset({".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", ".hypothesis",
                          ".parcel-cache", ".next", ".turbo", ".gradle", ".idea"})
MAX_ARCHIVOS = 20000


def _es_cache(raiz: str, nombre: str) -> bool:
    n = nombre.lower()
    return (n in PODAR or n in CACHES_PUNTO or n.endswith("_cache") or n.endswith(".cache")
            or os.path.exists(os.path.join(raiz, nombre, "CACHEDIR.TAG")))

MAX_SEGUNDOS = 15.0


MOTIVO_HOME = "carpeta personal del usuario: no se recorre"


def aviso_carpeta(motor: str, motivo: str | None = None) -> str:
    """Aviso para el usuario cuando no se pueden listar los cambios; dice el motivo real que dio instantanea_limitada."""
    if motivo == MOTIVO_HOME:
        return f"es tu carpeta personal: no listo los cambios; usa /{motor} cd <proyecto>"
    razon = f" ({motivo})" if motivo else ""
    return f"carpeta demasiado grande para listar los cambios{razon}: usa /{motor} cd <tu proyecto>"


def aviso_carpeta_grande(motor: str) -> str:  # compatibilidad con quien no pasa motivo
    return aviso_carpeta(motor, f"más de {MAX_ARCHIVOS:,} archivos".replace(",", "."))


def _es_home(base: Path) -> bool:
    try:
        return normalizar(base) == normalizar(Path.home())
    except (OSError, RuntimeError):
        return False


def instantanea_limitada(cwd: str | Path, max_archivos: int | None = None,
                         max_s: float | None = None) -> tuple[dict[str, str] | None, str | None]:
    """(instantanea, None) o (None, motivo) si la carpeta es el home o pasa del tope de archivos o de tiempo."""
    if max_archivos is None:  # CONSOLA_MAX_ARCHIVOS / CONSOLA_MAX_SEGUNDOS: solo para pruebas
        max_archivos = int(os.environ.get("CONSOLA_MAX_ARCHIVOS", MAX_ARCHIVOS))
    if max_s is None:
        max_s = float(os.environ.get("CONSOLA_MAX_SEGUNDOS", MAX_SEGUNDOS))
    base = Path(cwd).resolve()
    if _es_home(base):
        return None, MOTIVO_HOME
    resultado: dict[str, str] = {}
    if not base.exists():
        return resultado, None
    limite = time.monotonic() + max_s
    visibles = 0
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not _es_cache(root, d)]
        if time.monotonic() > limite:
            return None, f"más de {max_s:g} s para listar la carpeta"
        r_path = Path(root)
        for file in files:
            visibles += 1
            if visibles > max_archivos or time.monotonic() > limite:
                return None, f"más de {max_archivos} archivos o {max_s:g} s para listar la carpeta"
            f_path = r_path / file
            try:
                rel_str = str(f_path.relative_to(base)).replace(chr(92), '/')
                st = f_path.stat()
                size = st.st_size
                if size > 20 * 1024 * 1024:
                    resultado[rel_str] = f"t{size}-m{st.st_mtime_ns}"
                else:
                    h = hashlib.sha256()
                    with open(f_path, "rb") as f:
                        while chunk := f.read(65536):
                            h.update(chunk)
                    resultado[rel_str] = h.hexdigest()
            except OSError:
                continue  # archivo borrado o bloqueado mientras se recorre
    return resultado, None


def instantanea(cwd: str | Path) -> dict[str, str]:
    """API de siempre: dict ruta->huella; vacío si la carpeta no se puede listar (ver instantanea_limitada)."""
    inst, _ = instantanea_limitada(cwd)
    return inst or {}

def cambiados(antes: dict[str, str], despues: dict[str, str]) -> list[str]:
    k_antes = set(antes.keys())
    k_despues = set(despues.keys())

    añadidos = k_despues - k_antes
    borrados = k_antes - k_despues
    comunes = k_antes & k_despues

    cambiados_set = {k for k in comunes if antes[k] != despues[k]}

    todos = sorted(list(añadidos | borrados | cambiados_set))
    return todos

_PS_WMI = r"""
$ErrorActionPreference = 'Stop'
$si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $env:CL_CMD
    CurrentDirectory = $env:CL_CWD
    ProcessStartupInformation = $si
}
if ($res.ReturnValue -ne 0) { [Console]::Error.WriteLine("ReturnValue=" + $res.ReturnValue); exit 1 }
[Console]::Out.WriteLine([string]$res.ProcessId)
"""


def _lanzar_wmi(argv: list[str], cwd: str) -> int:
    codificado = base64.b64encode(_PS_WMI.encode("utf-16-le")).decode("ascii")
    env = dict(os.environ)
    env["CL_CMD"] = subprocess.list2cmdline([str(a) for a in argv])
    env["CL_CWD"] = str(cwd)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", codificado],
        capture_output=True, text=True, timeout=30, env=env,
        creationflags=0x08000000,  # CREATE_NO_WINDOW
    )
    if r.returncode != 0:
        raise OSError(f"WMI Create fallo (rc={r.returncode}): {r.stderr.strip()[:300]}")
    lineas = r.stdout.strip().splitlines()
    if not lineas or not lineas[-1].strip().isdigit():
        raise OSError(f"WMI Create no devolvio PID: {r.stdout!r}")
    return int(lineas[-1].strip())


def _lanzar_popen(argv: list[str], cwd: str) -> int:
    base = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
    breakaway = 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
    comunes = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, close_fds=True)
    try:
        return subprocess.Popen(argv, creationflags=base | breakaway, **comunes).pid
    except OSError:
        # El Job no permite BREAKAWAY: se repite sin el flag.
        return subprocess.Popen(argv, creationflags=base, **comunes).pid


def lanzar_sobreviviente_detalle(argv: list[str], cwd: str) -> tuple[int, str]:
    """Lanza un proceso que sobrevive al cierre del Job del padre. Devuelve (pid, 'wmi'|'popen')."""
    if sys.platform == "win32":
        try:
            return _lanzar_wmi(argv, cwd), "wmi"
        except (OSError, subprocess.SubprocessError):
            pass
    return _lanzar_popen(argv, cwd), "popen"


def lanzar_sobreviviente(argv: list[str], cwd: str) -> int:
    return lanzar_sobreviviente_detalle(argv, cwd)[0]
