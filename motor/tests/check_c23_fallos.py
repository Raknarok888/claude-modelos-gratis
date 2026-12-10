#!/usr/bin/env python3
"""C23: router/fallos.py saca la tabla de fallos por modelo: intentos, ok, % fallo, causa principal, tiempo perdido
estimado y estado (lista negra manual / cuarentena hasta HH:MM / sano).

 a) sobre un log sintético con cuentas hechas a mano: columnas y cálculo exactos (también en --json);
 b) sobre el log real: corre, tiene las columnas y la lista negra manual del catálogo sale en su fila.
Imprime COMPROBADOS n; falla con assert."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import util

FALLOS = util.RAIZ / "router" / "fallos.py"
COLUMNAS = ["modelo", "intentos", "ok", "%fallo", "causa", "perdido", "estado"]


def correr(*args, env=None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(FALLOS), *args], capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {})), timeout=120)


def fila(hace_s: float, destino, status, ms, intentos, modo="libre") -> dict:
    return {"modo": modo, "pedido": "libre/medio", "nivel": "medio", "destino": destino, "status": status, "ms": ms,
            "intentos": intentos, "t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - hace_s))}


def main() -> None:
    n = 0
    tmp = Path(tempfile.mkdtemp(prefix="ml_c23_"))
    try:
        filas = [
            fila(600, None, "fallo", 300000, [["A", "red-TimeoutError"]]),           # A pierde 300 s
            fila(590, None, "fallo", 1000, [["A", 429], ["B", 429]]),                # 0,5 s cada uno
            fila(580, "B", 200, 4000, [["A", "red-TimeoutError"]]),                  # A: mediana de sus timeouts, 300 s
            fila(570, "A", 200, 5000, [["B", 500, 1200]]),                           # B: 1,2 s medido
            fila(560, "B", 200, 3000, [["C", "contexto"]]),                          # C no es un intento del modelo
            fila(550, "B", "cortado", 7000, []),                                     # B: stream cortado, 7 s
            fila(5 * 86400, None, "fallo", 100, [["A", 429]]),                       # fuera de --dias 3
            fila(540, "anthropic", 200, 900, None, modo="anthropic"),                # no es del modo libre
            fila(530, None, "fallo", 200, [["B", 429]]),                             # B: 0,2 s
            fila(520, "D", 200, 100, []),
        ]
        log = tmp / "peticiones.jsonl"
        log.write_text("".join(json.dumps(f) + "\n" for f in filas) + "esto no es json\n", encoding="utf-8")
        catalogo = tmp / "catalogo.json"
        catalogo.write_text(json.dumps({"modelos": {}, "niveles": {},
                                        "lista_negra": {"A": {"motivo": "timeouts", "desde": "2026-10-22"}}}),
                            encoding="utf-8")
        hasta = time.time() + 3600
        estado = tmp / "estado.json"
        estado.write_text(json.dumps({"modo": "libre", "cuarentena": {"B": {"hasta": hasta, "motivo": "x"}}}),
                          encoding="utf-8")
        base = ["--dias", "3", "--log", str(log), "--catalogo", str(catalogo), "--estado", str(estado)]

        # a1. --json con las cuentas exactas
        p = correr(*base, "--json")
        assert p.returncode == 0, p.stderr[-800:]
        d = {x["modelo"]: x for x in json.loads(p.stdout)}
        assert set(d) == {"A", "B", "D"}, sorted(d)
        a, b, dd = d["A"], d["B"], d["D"]
        assert (a["intentos"], a["ok"], a["pct_fallo"], a["causa"]) == (4, 1, 75.0, "red-TimeoutError"), a
        assert abs(a["perdido_s"] - 600.5) < 0.01, a
        assert a["estado"] == "lista negra manual", a
        n += 1
        assert (b["intentos"], b["ok"], b["pct_fallo"], b["causa"]) == (6, 2, 66.7, "429"), b
        assert abs(b["perdido_s"] - 8.9) < 0.01, b
        assert b["estado"] == "cuarentena hasta " + time.strftime("%H:%M", time.localtime(hasta)), b
        n += 1
        assert (dd["intentos"], dd["ok"], dd["pct_fallo"], dd["perdido_s"], dd["estado"]) == (1, 1, 0.0, 0.0, "sano"), dd
        n += 1

        # a2. la tabla en texto: cabecera con todas las columnas, una fila por modelo, ordenada por tiempo perdido
        p = correr(*base)
        assert p.returncode == 0, p.stderr[-800:]
        lineas = [x for x in p.stdout.splitlines() if x.strip()]
        cab = [i for i, x in enumerate(lineas) if x.split()[:1] == ["modelo"]]
        assert cab, p.stdout
        cabecera = lineas[cab[0]].split()
        assert all(c in cabecera for c in COLUMNAS), cabecera
        cuerpo = [x.split()[0] for x in lineas[cab[0] + 1:] if x.split()[0] in ("A", "B", "D")]
        assert cuerpo == ["A", "B", "D"], p.stdout
        assert "lista negra manual" in p.stdout and "cuarentena hasta" in p.stdout, p.stdout
        n += 1

        # b. el log real (si existe): corre, tiene columnas y la lista negra manual del catálogo aparece
        real = Path(os.environ.get("MODELOS_LIBRES_HOME") or (Path.home() / ".modelos-libres")) / "peticiones.jsonl"
        if real.exists():
            p = correr("--dias", "3")
            assert p.returncode == 0, p.stderr[-800:]
            assert all(c in p.stdout for c in COLUMNAS), p.stdout[:500]
            negra = json.loads((util.RAIZ / "catalogo.json").read_text(encoding="utf-8")).get("lista_negra", {})
            assert negra, "catalogo.json sin lista_negra"
            for alias in negra:
                filas_m = [x for x in p.stdout.splitlines() if x.split()[:1] == [alias]]
                if filas_m:
                    assert "lista negra manual" in filas_m[0], filas_m[0]
            print(p.stdout.strip())
        n += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"COMPROBADOS {n}")
    assert n == 5, n


if __name__ == "__main__":
    main()
