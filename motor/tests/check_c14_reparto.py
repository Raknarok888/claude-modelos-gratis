"""C14: el router mide de qué está hecho el contexto que Claude Code manda a Anthropic.

El 19-10 la primera petición de una sesión nueva escribió 258.573 tokens en caché con 279 herramientas y 0 diferidas,
y cada llamada siguiente los relee. Sin saber cuánto es de cada servidor MCP, de las herramientas propias, del sistema o
de los mensajes no se puede decidir qué recortar. Sin red: solo funciones.
"""
import sys

import util

sys.path.insert(0, str(util.RAIZ / "router"))
import router as R  # noqa: E402

comprobados = 0

esquema = {"type": "object", "properties": {f"p{i}": {"type": "string", "description": "x" * 400} for i in range(10)}}
higgs = [{"name": f"mcp__higgsfield__h{i}", "description": "d" * 3500, "input_schema": esquema} for i in range(10)]
gemini = [{"name": f"mcp__gemini-notebook-mcp__g{i}", "description": "d" * 700, "input_schema": esquema}
          for i in range(5)]
diferida = [{"name": "mcp__acme__orden", "description": "d" * 7000, "input_schema": esquema, "defer_loading": True}]
propias = [{"name": "Read", "description": "r" * 3500, "input_schema": {"type": "object", "properties": {}}}]
cuerpo = {"model": "claude-opus-5-5", "system": [{"type": "text", "text": "s" * 7000}],
          "messages": [{"role": "user", "content": "m" * 35000}], "tools": propias + higgs + gemini + diferida}

r = R.reparto(cuerpo)
assert set(r) >= {"sistema", "mensajes", "herr_propias", "herr_mcp", "n_diferidas", "est_diferidas"}, r
comprobados += 1
assert r["n_mensajes"] == 1, r
assert 1800 <= r["sistema"] <= 2300, r["sistema"]
assert 9500 <= r["mensajes"] <= 10500, r["mensajes"]
assert 900 <= r["herr_propias"] <= 1200, r["herr_propias"]
comprobados += 1
assert set(r["herr_mcp"]) == {"higgsfield", "gemini-notebook-mcp"}, r["herr_mcp"]
assert r["herr_mcp"]["higgsfield"] > 3 * r["herr_mcp"]["gemini-notebook-mcp"], r["herr_mcp"]
comprobados += 1
# lo diferido no está en el contexto: se cuenta aparte y no entra en herr_mcp
assert r["n_diferidas"] == 1 and r["est_diferidas"] > 2000, r
comprobados += 1
# la suma cuadra con la estimación de lo visible
visible = R.estimar_visible(cuerpo)
suma = r["sistema"] + r["mensajes"] + r["herr_propias"] + sum(r["herr_mcp"].values())
assert abs(suma - visible) < visible * 0.03, (suma, visible)
comprobados += 1
# un cuerpo raro no rompe el registro
assert R.reparto({"messages": "x"})["herr_mcp"] == {}
comprobados += 1

# cada fila del log lleva el % de 5 h que la línea de estado dejó en el estado del semáforo (para medir pesos)
import json  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    ruta = Path(d) / "estado_sesion.json"
    assert R.pct_sesion(ruta) == {}, "sin archivo no hay pct"
    ruta.write_text(json.dumps({"rate_limits": {"five_hour": {"used_percentage": 20, "resets_at": 1792473600}},
                                "escrito_en": 1792467780}), encoding="utf-8")
    assert R.pct_sesion(ruta) == {"pct5": 20, "reset5": 1792473600, "pct_t": 1792467780}, R.pct_sesion(ruta)
    ruta.write_text("{roto", encoding="utf-8")
    assert R.pct_sesion(ruta) == {}
comprobados += 1

print(f"COMPROBADOS {comprobados}")
