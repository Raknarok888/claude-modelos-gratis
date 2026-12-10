import os
import sys
import time
import tempfile
import threading
import subprocess
from pathlib import Path
import ctypes

ROOT = Path(__file__).resolve().parent.parent  # la copia en la que está este test
sys.path.insert(0, str(ROOT))

from consola import comun

def test_normalizar():
    p = ROOT / "consola" / "comun.py"
    norm = comun.normalizar(p)
    assert isinstance(norm, str)
    assert "\\" not in norm
    if sys.platform == "win32":
        assert norm == norm.lower()
    print("test_normalizar OK")

def test_json_atomico():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.json"
        datos = {"hola": "mundo", "numero": 123}
        comun.escribir_json(p, datos)
        leido = comun.leer_json(p)
        assert leido == datos

        inexistente = Path(tmp) / "no_existe.json"
        assert comun.leer_json(inexistente, "defecto") == "defecto"

        with open(p, "w", encoding="utf-8") as f:
            f.write("{ json roto ...")
        assert comun.leer_json(p, "respaldo") == "respaldo"
    print("test_json_atomico OK")

def test_pid_vivo():
    pid_actual = os.getpid()
    assert comun.pid_vivo(pid_actual) is True
    assert comun.pid_vivo(99999999) is False
    assert comun.pid_vivo(0) is False
    assert comun.pid_vivo(-1) is False
    print("test_pid_vivo OK")

def test_candado():
    with tempfile.TemporaryDirectory() as tmp:
        raiz_temp = Path(tmp) / ".consola-lateral"
        original_raiz = comun.RAIZ
        comun.RAIZ = raiz_temp
        try:
            cwd = Path(tmp) / "proyecto_prueba"
            cwd.mkdir()

            pid = os.getpid()

            dueno = comun.tomar_carpeta(cwd, "motorA", "t1", pid)
            assert dueno is None

            info = comun.quien_ocupa(cwd)
            assert info is not None
            assert info["trabajo_id"] == "t1"
            assert info["motor"] == "motorA"

            dueno2 = comun.tomar_carpeta(cwd, "motorB", "t2", pid)
            assert dueno2 is not None
            assert dueno2["trabajo_id"] == "t1"

            comun.soltar_carpeta(cwd, "t2")
            assert comun.quien_ocupa(cwd) is not None

            comun.soltar_carpeta(cwd, "t1")
            assert comun.quien_ocupa(cwd) is None

            comun.tomar_carpeta(cwd, "motorA", "t3", 99999999)
            dueno3 = comun.tomar_carpeta(cwd, "motorB", "t4", pid)
            assert dueno3 is None
            assert comun.quien_ocupa(cwd)["trabajo_id"] == "t4"
            comun.soltar_carpeta(cwd, "t4")

            avisos = []
            def callback_aviso(msg):
                avisos.append(msg)

            comun.tomar_carpeta(cwd, "motorA", "t_ocupado", pid)

            def liberar_despues():
                time.sleep(1.0)
                comun.soltar_carpeta(cwd, "t_ocupado")

            h = threading.Thread(target=liberar_despues)
            h.start()

            exito = comun.esperar_carpeta(cwd, "motorB", "t_espera", pid, callback_aviso, cada_s=0.2, max_s=5.0)
            h.join()

            assert exito is True
            assert len(avisos) == 1
            assert avisos[0] == "carpeta ocupada: motorA está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela", avisos[0]
            comun.soltar_carpeta(cwd, "t_espera")

        finally:
            comun.RAIZ = original_raiz
    print("test_candado OK")

def test_instantanea():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        base.mkdir()

        (base / "src").mkdir()
        (base / ".git").mkdir()
        (base / "node_modules").mkdir()
        (base / "__pycache__").mkdir()

        f1 = base / "src" / "main.py"
        f1.write_text("print('hola')", encoding="utf-8")

        f_git = base / ".git" / "config"
        f_git.write_text("gitconfig", encoding="utf-8")

        f_node = base / "node_modules" / "pkg.js"
        f_node.write_text("node", encoding="utf-8")

        f_oculto = base / ".oculto.txt"
        f_oculto.write_text("oculto", encoding="utf-8")

        inst1 = comun.instantanea(base)
        assert "src/main.py" in inst1
        assert ".git/config" not in inst1
        assert "node_modules/pkg.js" not in inst1
        assert ".oculto.txt" in inst1  # T25: los archivos con punto cuentan; solo .git y cachés se podan

        f2 = base / "src" / "util.py"
        f2.write_text("util", encoding="utf-8")

        f1.write_text("print('cambiado')", encoding="utf-8")

        inst2 = comun.instantanea(base)

        diffs = comun.cambiados(inst1, inst2)
        assert "src/util.py" in diffs
        assert "src/main.py" in diffs

        f2.unlink()
        inst3 = comun.instantanea(base)
        diffs2 = comun.cambiados(inst2, inst3)
        assert "src/util.py" in diffs2

    print("test_instantanea OK")

def _padre_de(pid):
    """ParentProcessId via Toolhelp32 (sin WMI, independiente del codigo bajo prueba)."""
    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                    ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                    ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    assert snap not in (None, ctypes.c_void_p(-1).value), "Toolhelp32 fallo"
    try:
        pe = PE32()
        pe.dwSize = ctypes.sizeof(pe)
        ok = k.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(pe))
        while ok:
            if pe.th32ProcessID == pid:
                return pe.th32ParentProcessID
            ok = k.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(pe))
    finally:
        k.CloseHandle(ctypes.c_void_p(snap))
    return None


def _matar_por_pid_exacto(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x0001, False, int(pid))  # PROCESS_TERMINATE
    assert h, f"no pude abrir el pid {pid} para matarlo"
    try:
        assert k.TerminateProcess(h, 0), f"TerminateProcess fallo para {pid}"
    finally:
        k.CloseHandle(h)


def test_instantanea_poda_y_tope():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "casa"
        base.mkdir()
        for d in ("AppData/Local", ".git", "node_modules", "__pycache__", ".venv", "venv", ".cache", ".npm",
                  ".cargo", ".rustup", "bueno"):
            (base / d).mkdir(parents=True)
            (base / d / "x.txt").write_text("x", encoding="utf-8")
        inst, motivo = comun.instantanea_limitada(base)
        assert motivo is None, motivo
        assert list(inst) == ["bueno/x.txt"], list(inst)
        # tope de archivos: arbol falso grande, tope bajado por parametro
        grande = Path(tmp) / "grande"
        for i in range(30):
            (grande / f"d{i}").mkdir(parents=True)
            (grande / f"d{i}" / "a.txt").write_text(str(i), encoding="utf-8")
        inst, motivo = comun.instantanea_limitada(grande, max_archivos=10)
        assert inst is None and motivo, (inst, motivo)
        inst, motivo = comun.instantanea_limitada(grande, max_archivos=30)
        assert motivo is None and len(inst) == 30
        # tope de tiempo
        inst, motivo = comun.instantanea_limitada(grande, max_s=-1)
        assert inst is None and motivo, (inst, motivo)
        # la API vieja sigue: dict (vacio si no cabe)
        assert isinstance(comun.instantanea(base), dict)
        # el home de usuario no se recorre
        orig = comun.Path.home
        try:
            comun.Path.home = staticmethod(lambda: base)
            inst, motivo = comun.instantanea_limitada(base)
            assert inst is None and motivo, (inst, motivo)
        finally:
            comun.Path.home = orig
        assert comun.aviso_carpeta("m", comun.MOTIVO_HOME) == "es tu carpeta personal: no listo los cambios; usa /m cd <proyecto>"
        assert "más de 3 archivos" in comun.aviso_carpeta("m", "más de 3 archivos o 15 s para listar la carpeta")
        assert "20.000" in comun.aviso_carpeta_grande("testmotor") and "/testmotor cd" in comun.aviso_carpeta_grande("testmotor")
    print("test_instantanea_poda_y_tope OK")


def test_instantanea_archivos_con_punto():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "p"
        for d in (".github/workflows", ".git/objects", ".venv/lib", ".cache", ".npm", ".cargo", ".rustup", ".config", "node_modules/x"):
            (base / d).mkdir(parents=True)
            (base / d / "f.txt").write_text("x", encoding="utf-8")
        for d in (".ruff_cache/0.15", ".pytest_cache", ".mypy_cache", ".tox", ".idea", ".next", "foo_cache", "x.cache", "rara"):
            (base / d).mkdir(parents=True)
            (base / d / "f.txt").write_text("x", encoding="utf-8")
        (base / "rara" / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55", encoding="utf-8")
        (base / ".ruff_cache" / ".gitignore").write_text("*", encoding="utf-8")
        for f in (".gitignore", ".env", "a.py"):
            (base / f).write_text("x", encoding="utf-8")
        inst, motivo = comun.instantanea_limitada(base)
        assert motivo is None
        assert sorted(inst) == [".config/f.txt", ".env", ".github/workflows/f.txt", ".gitignore", "a.py"], sorted(inst)
        antes = dict(inst)
        (base / ".env").write_text("cambiado", encoding="utf-8")
        assert comun.cambiados(antes, comun.instantanea(base)) == [".env"]
    print("test_instantanea_archivos_con_punto OK")


_AYUDANTE = r"""
import os, sys, time
from pathlib import Path
raiz, cwd, nombre, ronda, salir_ya = sys.argv[1:6]
os.environ["CONSOLA_LATERAL_RAIZ"] = raiz
sys.path.insert(0, sys.argv[6])
from consola import comun
rd = Path(raiz) / "rondas" / ronda
while time.time() < float(salir_ya):
    pass
r = comun.tomar_carpeta(cwd, nombre, "t" + nombre + ronda, os.getpid())
(rd / (nombre + ".res")).write_text("DUENO" if r is None else "OTRO")
while not (rd / "fin").exists():  # sigue vivo hasta que el padre lo suelte: si no, su candado pasaria a ser "muerto"
    time.sleep(0.01)
"""


def test_candado_muerto_carrera_procesos():
    """Dos PROCESOS ven el mismo candado muerto a la vez: en cada ronda, un solo dueño."""
    with tempfile.TemporaryDirectory() as tmp:
        raiz = Path(tmp) / ".cl"
        cwd = Path(tmp) / "p"
        cwd.mkdir()
        ayu = Path(tmp) / "ayu.py"
        ayu.write_text(_AYUDANTE, encoding="utf-8")
        original = comun.RAIZ
        comun.RAIZ = raiz
        try:
            for ronda in range(20):
                rd = raiz / "rondas" / str(ronda)
                rd.mkdir(parents=True)
                comun.tomar_carpeta(cwd, "m", f"muerto{ronda}", 99999999)
                salir = time.time() + 1.0
                ps = [subprocess.Popen([sys.executable, str(ayu), str(raiz), str(cwd), x, str(ronda), str(salir), str(ROOT)])
                      for x in ("A", "B")]
                try:
                    fin = time.time() + 30
                    while time.time() < fin and not all((rd / f"{x}.res").exists() for x in ("A", "B")):
                        time.sleep(0.02)
                    res = {x: (rd / f"{x}.res").read_text() if (rd / f"{x}.res").exists() else "NADA" for x in ("A", "B")}
                    assert sorted(res.values()) == ["DUENO", "OTRO"], (ronda, res)
                finally:
                    (rd / "fin").write_text("x")
                    for p_ in ps:
                        p_.wait(timeout=20)
                comun.soltar_carpeta(cwd, "tA%d" % ronda)
                comun.soltar_carpeta(cwd, "tB%d" % ronda)
        finally:
            comun.RAIZ = original
    print("test_candado_muerto_carrera_procesos OK")


def test_candado_muerto_carrera():
    """Dos hilos ven el mismo candado muerto: nunca los dos duenos a la vez."""
    with tempfile.TemporaryDirectory() as tmp:
        original = comun.RAIZ
        comun.RAIZ = Path(tmp) / ".cl"
        try:
            cwd = Path(tmp) / "p"
            cwd.mkdir()
            for ronda in range(40):
                comun.tomar_carpeta(cwd, "m", f"muerto{ronda}", 99999999)
                res = {}
                barrera = threading.Barrier(2)

                def hilo(nombre):
                    barrera.wait()
                    res[nombre] = comun.tomar_carpeta(cwd, nombre, f"t{nombre}{ronda}", os.getpid())

                hs = [threading.Thread(target=hilo, args=(x,)) for x in ("A", "B")]
                [h.start() for h in hs]
                [h.join() for h in hs]
                duenos = [k for k, v in res.items() if v is None]
                assert len(duenos) == 1, (ronda, res)
                comun.soltar_carpeta(cwd, f"t{duenos[0]}{ronda}")
        finally:
            comun.RAIZ = original
    print("test_candado_muerto_carrera OK")


def test_supervivencia_job():
    if sys.platform != "win32":
        print("test_supervivencia_job saltado (no win32)")
        return

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    job = kernel32.CreateJobObjectW(None, None)
    assert job, "CreateJobObjectW fallo"
    job = ctypes.c_void_p(job)

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                    ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", ctypes.c_ulong),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", ctypes.c_ulong),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", ctypes.c_ulong),
                    ("SchedulingClass", ctypes.c_ulong)]

    class IOC(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class EXT(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IOC),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    info = EXT()
    info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE, sin BREAKAWAY_OK
    assert kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)),         "SetInformationJobObject fallo"

    pid_sup = None
    p_intermedio = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            senal = Path(tmp) / "senal.txt"
            salida = Path(tmp) / "salida.txt"
            script = Path(tmp) / "intermedio.py"
            script.write_text(f"""
import sys, time
from pathlib import Path
senal = Path(r"{senal}")
salida = Path(r"{salida}")
while not senal.exists():
    time.sleep(0.05)
sys.path.insert(0, r"{ROOT}")
from consola import comun
pid, metodo = comun.lanzar_sobreviviente_detalle([sys.executable, "-c", "import time; time.sleep(60)"], r"{ROOT}")
salida.write_text(f"{{pid}} {{metodo}}", encoding="utf-8")
time.sleep(60)
""", encoding="utf-8")

            p_intermedio = subprocess.Popen([sys.executable, str(script)])
            kernel32.OpenProcess.restype = ctypes.c_void_p
            h_proc = kernel32.OpenProcess(0x1F0FFF, False, p_intermedio.pid)
            assert h_proc, "no pude abrir el intermedio"
            try:
                assert kernel32.AssignProcessToJobObject(job, ctypes.c_void_p(h_proc)),                     "AssignProcessToJobObject fallo"
            finally:
                kernel32.CloseHandle(ctypes.c_void_p(h_proc))
            senal.write_text("ok", encoding="utf-8")

            t0 = time.time()
            while not salida.exists() and (time.time() - t0) < 30:
                time.sleep(0.1)
            assert salida.exists(), "el intermedio no devolvio ningun PID en 30 s"
            time.sleep(0.2)
            pid_txt, metodo = salida.read_text(encoding="utf-8").split()
            pid_sup = int(pid_txt)

            assert metodo == "wmi", f"el metodo fue {metodo!r}, se exigia 'wmi'"
            assert comun.pid_vivo(pid_sup), "el superviviente no esta vivo nada mas lanzarlo"
            padre = _padre_de(pid_sup)
            assert padre != p_intermedio.pid,                 f"el padre del superviviente ({padre}) es el intermedio: no salio del arbol"

            assert kernel32.TerminateJobObject(job, 0), "TerminateJobObject fallo"
            p_intermedio.wait(timeout=10)  # el intermedio SI muere con el Job
            time.sleep(3.0)
            assert comun.pid_vivo(pid_sup), "El proceso superviviente murio al cerrar el Job"
    finally:
        if pid_sup:
            if comun.pid_vivo(pid_sup):
                _matar_por_pid_exacto(pid_sup)
        if p_intermedio is not None and p_intermedio.poll() is None:
            _matar_por_pid_exacto(p_intermedio.pid)
        kernel32.CloseHandle(job)
    assert not comun.pid_vivo(pid_sup), "no pude limpiar el superviviente"
    print("test_supervivencia_job OK")


def main():
    test_normalizar()
    test_json_atomico()
    test_pid_vivo()
    test_candado()
    test_instantanea()
    test_instantanea_poda_y_tope()
    test_candado_muerto_carrera()
    test_instantanea_archivos_con_punto()
    test_candado_muerto_carrera_procesos()
    test_supervivencia_job()
    print("COMPROBADOS 10")

if __name__ == "__main__":
    main()
