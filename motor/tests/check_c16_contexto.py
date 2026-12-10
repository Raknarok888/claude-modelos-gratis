"""C16: el router mide el coste de contexto en la ventana de 5h y calcula pesos por tipo de token."""
import json
import random
import sys
import tempfile
import time
from pathlib import Path

import util

sys.path.insert(0, str(util.RAIZ / "router"))
import contexto as C  # noqa: E402

comprobados = 0

# a) ultimo_inicio: devuelve la última fila con "reparto" o None
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "peticiones.jsonl"
    # Sin reparto
    log.write_text('{"t": "2026-10-19 10:00:00", "destino": "anthropic"}\n', encoding="utf-8")
    assert C.ultimo_inicio(str(log)) is None
    comprobados += 1
    # Con reparto: devuelve la ÚLTIMA (la primera petición de la sesión más reciente), no la primera
    rep1 = {"sistema": 1000, "mensajes": 5000, "herr_propias": 500, "herr_mcp": {"srv1": 200}, "n_diferidas": 1, "est_diferidas": 50}
    rep2 = {"sistema": 3000, "mensajes": 20000, "herr_propias": 800, "herr_mcp": {"srv1": 300}, "n_diferidas": 0, "est_diferidas": 0}
    log.write_text(
        '{"t": "2026-10-19 10:00:00", "destino": "anthropic"}\n'
        f'{{"t": "2026-10-19 10:05:00", "destino": "anthropic", "reparto": {json.dumps(rep1)}}}\n'
        '{"t": "2026-10-19 10:10:00", "destino": "anthropic"}\n'
        f'{{"t": "2026-10-19 10:15:00", "destino": "anthropic", "reparto": {json.dumps(rep2)}}}\n'
        '{"t": "2026-10-19 10:20:00", "destino": "anthropic"}\n',
        encoding="utf-8"
    )
    # Filas sin n_mensajes (antes del 20-10) no cuentan como arranque: no se sabe si lo eran.
    assert C.ultimo_inicio(str(log)) is None
    rep1["n_mensajes"] = 2
    rep2["n_mensajes"] = 2
    # 20-10: Claude Code reenvía a veces el cuerpo entero a mitad de sesión (199k de mensajes); esa fila trae
    # reparto pero no es un arranque. Arranque = 3 mensajes o menos (la primera petición real trajo 2).
    rep3 = dict(rep2, sistema=7777, mensajes=199000, n_mensajes=40)
    log.write_text(
        '{"t": "2026-10-19 10:00:00", "destino": "anthropic"}\n'
        f'{{"t": "2026-10-19 10:05:00", "destino": "anthropic", "reparto": {json.dumps(rep1)}}}\n'
        '{"t": "2026-10-19 10:10:00", "destino": "anthropic"}\n'
        f'{{"t": "2026-10-19 10:15:00", "destino": "anthropic", "reparto": {json.dumps(rep2)}}}\n'
        f'{{"t": "2026-10-19 10:18:00", "destino": "anthropic", "reparto": {json.dumps(rep3)}}}\n'
        '{"t": "2026-10-19 10:20:00", "destino": "anthropic"}\n',
        encoding="utf-8"
    )
    fila = C.ultimo_inicio(str(log))
    assert fila is not None and fila["reparto"]["sistema"] == 3000 and fila["t"] == "2026-10-19 10:15:00", fila
    comprobados += 1

# b) exigir: lanza AssertionError si visible > 80000 o sum(herr_mcp) > 5000
fila_ok = {
    "reparto": {"sistema": 5000, "mensajes": 30000, "herr_propias": 2000, "herr_mcp": {"srv1": 1000, "srv2": 500}, "n_diferidas": 0, "est_diferidas": 0}
}
C.exigir(fila_ok)  # no debe lanzar
comprobados += 1

fila_mal_visible = {
    "reparto": {"sistema": 50000, "mensajes": 40000, "herr_propias": 5000, "herr_mcp": {}, "n_diferidas": 0, "est_diferidas": 0}
}
try:
    C.exigir(fila_mal_visible)
    assert False, "debía lanzar"
except AssertionError:
    pass
comprobados += 1

fila_mal_mcp = {
    "reparto": {"sistema": 5000, "mensajes": 20000, "herr_propias": 2000, "herr_mcp": {"srv1": 3000, "srv2": 2500}, "n_diferidas": 0, "est_diferidas": 0}
}
try:
    C.exigir(fila_mal_mcp)
    assert False, "debía lanzar"
except AssertionError:
    pass
comprobados += 1

# c) pesos: con datos sintéticos donde Δpct5 = 2e-6·cache_lee + 1e-5·cache_escribe + 4e-5·tokens_out
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "peticiones.jsonl"
    semaforo = Path(tmp) / "registro.jsonl"

    # Semáforo: intervalos de 1 en 1 pct5, mismo reset5
    reset5 = int(time.time()) - 7200  # hace 2 h
    lineas_semaforo = []
    for i in range(12):  # 12 lecturas -> 11 intervalos
        lineas_semaforo.append(json.dumps({"t": reset5 + i * 300, "pct5": float(i), "reset5": reset5}))
    semaforo.write_text("\n".join(lineas_semaforo) + "\n", encoding="utf-8")

    # Log: filas anthropic con valores pseudoaleatorios (una semilla fija). Si las cuatro columnas
    # fueran funciones de la misma variable (o constantes) el ajuste sería singular y no recuperaría nada.
    # El pct5 de cada lectura siguiente es exactamente Δ = 2e-6·lee + 1e-5·escribe + 3e-7·entrada + 4e-5·salida.
    W = {"lee": 2e-6, "escribe": 1e-5, "entrada": 3e-7, "salida": 4e-5}
    azar = random.Random(16)
    fila_datos = []
    for i in range(11):  # 11 intervalos -> 11 filas, una por intervalo
        fila_datos.append((azar.randint(20000, 300000), azar.randint(5000, 120000),
                           azar.randint(100, 20000), azar.randint(100, 8000)))
    lineas_log = []
    for i, (lee, escribe, entrada, salida) in enumerate(fila_datos):
        t_log = reset5 + i * 300 + 100
        lineas_log.append(json.dumps({
            "t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_log)),
            "destino": "anthropic", "cache_lee": lee, "cache_escribe": escribe,
            "tokens_out": salida, "tokens_in": entrada}))
    log.write_text("\n".join(lineas_log) + "\n", encoding="utf-8")

    # el pct5 del semáforo cuadra con la fórmula: cada Δ es el coste exacto de su fila
    pcts = [0.0]
    for lee, escribe, entrada, salida in fila_datos:
        pcts.append(pcts[-1] + W["lee"] * lee + W["escribe"] * escribe
                    + W["entrada"] * entrada + W["salida"] * salida)
    lineas_semaforo = [json.dumps({"t": reset5 + i * 300, "pct5": round(pcts[i], 6), "reset5": reset5})
                       for i in range(12)]
    semaforo.write_text("\n".join(lineas_semaforo) + "\n", encoding="utf-8")

    resultado = C.pesos(str(log), str(semaforo))
    assert resultado["n"] == 11, resultado
    # cada peso recuperado con error menor del 10 %
    assert resultado["lee"] is not None and abs(resultado["lee"] - W["lee"]) / W["lee"] < 0.1, f"lee={resultado['lee']}"
    assert resultado["escribe"] is not None and abs(resultado["escribe"] - W["escribe"]) / W["escribe"] < 0.1, f"escribe={resultado['escribe']}"
    assert resultado["entrada"] is not None and abs(resultado["entrada"] - W["entrada"]) / W["entrada"] < 0.1, f"entrada={resultado['entrada']}"
    assert resultado["salida"] is not None and abs(resultado["salida"] - W["salida"]) / W["salida"] < 0.1, f"salida={resultado['salida']}"
    assert resultado["r2"] > 0.99, f"r2={resultado['r2']}"  # ajuste casi perfecto
    comprobados += 1

# d) con menos de 8 intervalos, pesos devuelve n y pesos a None
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "peticiones.jsonl"
    semaforo = Path(tmp) / "registro.jsonl"

    reset5 = int(time.time()) - 3600
    lineas_semaforo = []
    for i in range(5):  # solo 5 lecturas -> 4 intervalos
        lineas_semaforo.append(json.dumps({"t": reset5 + i * 300, "pct5": float(i), "reset5": reset5}))
    semaforo.write_text("\n".join(lineas_semaforo) + "\n", encoding="utf-8")

    lineas_log = []
    for i in range(4):
        t_log = reset5 + i * 300 + 100
        linea = {
            "t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_log)),
            "destino": "anthropic",
            "cache_lee": 100000,
            "cache_escribe": 50000,
            "tokens_out": 1000,
            "tokens_in": 5000
        }
        lineas_log.append(json.dumps(linea))
    log.write_text("\n".join(lineas_log) + "\n", encoding="utf-8")

    resultado = C.pesos(str(log), str(semaforo))
    assert resultado["n"] == 4, resultado
    assert resultado["lee"] is None
    assert resultado["escribe"] is None
    assert resultado["entrada"] is None
    assert resultado["salida"] is None
    assert resultado["r2"] is None
    comprobados += 1

# El registro del semáforo dejó de escribirse el 15-10: el router apunta en cada fila el % de 5 h que lee del estado
# de la sesión (pct5, reset5 y pct_t, la hora en que se escribió). Las lecturas salen del propio log, sin repetir.
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "peticiones.jsonl"
    reset5 = int(time.time()) - 7200
    W = {"lee": 2e-6, "escribe": 1e-5, "entrada": 3e-7, "salida": 4e-5}
    azar = random.Random(17)
    lineas, pct = [], 0.0
    for i in range(12):
        lee, escribe, entrada, salida = (azar.randint(20000, 300000), azar.randint(5000, 120000),
                                         azar.randint(100, 20000), azar.randint(100, 8000))
        t_fila = reset5 + i * 300 + 100
        for repetida in (0, 30):  # dos filas leen la misma escritura del estado: cuenta una vez
            lineas.append(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_fila + repetida)),
                                      "destino": "anthropic", "cache_lee": lee if not repetida else 0,
                                      "cache_escribe": escribe if not repetida else 0, "tokens_in": entrada if not repetida else 0,
                                      "tokens_out": salida if not repetida else 0,
                                      "pct5": round(pct, 6), "reset5": reset5, "pct_t": reset5 + i * 300}))
        pct += W["lee"] * lee + W["escribe"] * escribe + W["entrada"] * entrada + W["salida"] * salida
    lineas.append(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(reset5 + 12 * 300 + 100)),
                              "destino": "anthropic", "cache_lee": 0, "cache_escribe": 0, "tokens_in": 0,
                              "tokens_out": 0, "pct5": round(pct, 6), "reset5": reset5, "pct_t": reset5 + 12 * 300}))
    log.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    r = C.pesos(str(log), str(log))
    assert r["n"] == 12, r
    for k in W:
        assert r[k] is not None and abs(r[k] - W[k]) / W[k] < 0.1, (k, r[k])
comprobados += 1

# Revisor 19-10: con el % parado (Δ = 0 en todos los intervalos) cmd_peso cascaba al formatear R² = None, y una
# fecha mala en --desde se ignoraba sin avisar.
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "peticiones.jsonl"
    reset5 = int(time.time()) - 7200
    lineas = [json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(reset5 + i * 300 + 100)),
                          "destino": "anthropic", "cache_lee": 1000 * (i + 1), "cache_escribe": 10, "tokens_in": 2,
                          "tokens_out": 50 + i, "pct5": 21, "reset5": reset5, "pct_t": reset5 + i * 300})
              for i in range(12)]
    log.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    r = C.pesos(str(log), str(log))
    assert r["lee"] is None and r["n"] >= 8, f"sin movimiento del % no hay pesos que estimar: {r}"
    assert C.cmd_peso(str(log), str(log), None) == 1
    try:
        C.cmd_peso(str(log), str(log), "ayer")
        raise AssertionError("una fecha mala en --desde debe fallar")
    except SystemExit as e:
        assert e.code not in (0, None), e.code
comprobados += 1

print(f"COMPROBADOS {comprobados}")
