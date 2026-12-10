"""leer da hasta 30 mensajes enteros; si el total pasa del tope, caen los más viejos y lo dice."""
import sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "consola"))
import consola as c

assert c.MAX_LEER == 30
msgs = [{"n": i + 1, "trabajo_id": f"t{i}", "texto": f"tarea{i}", "estado": "hecho", "archivos_cambiados": [], "cwd": "x"} for i in range(40)]
est = {"mensajes": msgs, "cwd": "x", "modelo": "m"}
c.actualizar = lambda motor: est
c.trabajos = lambda motor: Path("/nada")
c.leer_trabajo = lambda motor, tid: {"modelo": "m"}
c.final_entero = lambda d: f"RESP-{d.name}"
t = c.cmd_leer(types.SimpleNamespace(ultimos=0), "opencode")
assert "RESP-t39" in t and "RESP-t10" in t and "RESP-t9\n" not in t + "\n", "por defecto 30"
assert t.count("] tú:") == 30
t = c.cmd_leer(types.SimpleNamespace(ultimos=99), "opencode")
assert t.count("] tú:") == 30
c.TOPE_TOTAL_LEER = 600
t = c.cmd_leer(types.SimpleNamespace(ultimos=30), "opencode")
assert "RESP-t39" in t and "más vieja" in t and t.count("] tú:") < 30, t
print("COMPROBADOS 5")
