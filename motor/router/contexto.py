#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Qué pesa el contexto que Claude Code manda a Anthropic y cuánto cuesta cada tipo de token.

Dos órdenes:
  inicio   el reparto de la última primera petición de una sesión (la última fila del log con «reparto»)
  peso     mínimos cuadrados de Δ% de 5h contra cache leído, cache escrito, entrada y salida

Formatos: log del router en ~/.modelos-libres/peticiones.jsonl (hora local "YYYY-MM-DD HH:MM:SS"),
lecturas del % en el mismo log (pct5 de 1 en 1, reset5 y pct_t en epoch, desde el 19-10) o en un JSONL del semáforo
con t, pct5 y reset5 (~/.claude/semaforo/registro.jsonl, que no se escribe desde el 15-10).
Sin red y sin bibliotecas: solo la estándar.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Tope de la meta: lo visible de la primera petición y el total de herramientas MCP.
MAX_VISIBLE = 80000
MAX_MCP = 5000

RUTA_LOG_DEFECTO = Path(os.environ.get("MODELOS_LIBRES_HOME") or (Path.home() / ".modelos-libres")) / "peticiones.jsonl"
# El registro del semáforo (~/.claude/semaforo/registro.jsonl) no se escribe desde el 15-10: las lecturas del % salen
# del log del router, que las apunta en cada fila desde el 19-10.
RUTA_SEMAFORO_DEFECTO = RUTA_LOG_DEFECTO


def _filas(ruta: str | Path, n: int = 3) -> list[dict]:
    """Las n últimas filas JSONL de un archivo grande: se busca el final y se lee solo lo necesario."""
    p = Path(ruta)
    if not p.exists():
        return []
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            fin = f.tell()
            trozo = 8192
            bruto = b""
            while fin > 0 and bruto.count(b"\n") <= n:
                paso = min(trozo, fin)
                f.seek(fin - paso)
                bruto = f.read(paso) + bruto
                fin -= paso
    except OSError:
        return []
    filas = []
    for linea in bruto.split(b"\n")[-n - 1:]:
        linea = linea.strip()
        if not linea:
            continue
        try:
            j = json.loads(linea)
            if isinstance(j, dict):
                filas.append(j)
        except Exception:
            pass
    return filas


def ultimo_inicio(ruta_log: str | Path) -> dict | None:
    """La última fila del log con reparto (una primera petición de sesión), o None si no hay ninguna."""
    # El reparto va en las primeras peticiones de cada sesión y luego pueden caer cientos de filas
    # de la sesión en curso: se escanea hacia atrás por bloques hasta dar con la clave «reparto».
    p = Path(ruta_log)
    if not p.exists():
        return None
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            fin = f.tell()
            trozo = 65536
            resto = b""
            while fin > 0:
                paso = min(trozo, fin)
                f.seek(fin - paso)
                bruto = f.read(paso) + resto
                fin -= paso
                lineas = bruto.split(b"\n")
                resto = lineas[0]  # la primera puede quedar cortada: se une con el bloque anterior
                for linea in reversed(lineas[1:]):
                    if b"reparto" in linea:
                        try:
                            j = json.loads(linea.strip())
                        except Exception:
                            continue
                        # Claude Code reenvía a veces el cuerpo entero a mitad de sesión: esa fila trae reparto pero
                        # no es un arranque. Arranque = 3 mensajes o menos (medido el 20-10: la primera trae 2); las
                        # filas sin n_mensajes (antes del 20-10) no cuentan.
                        if (isinstance(j, dict) and isinstance(j.get("reparto"), dict)
                                and j["reparto"].get("n_mensajes", 99) <= 3):
                            return j
    except OSError:
        return None
    return None


def exigir(fila: dict) -> None:
    """Lanza AssertionError si lo visible pasa de MAX_VISIBLE o si las herramientas MCP pasan de MAX_MCP."""
    r = fila.get("reparto") or {}
    mcp = sum((r.get("herr_mcp") or {}).values())
    visible = r.get("sistema", 0) + r.get("mensajes", 0) + r.get("herr_propias", 0) + mcp
    if visible > MAX_VISIBLE:
        raise AssertionError(f"visible {visible} > {MAX_VISIBLE}")
    if mcp > MAX_MCP:
        raise AssertionError(f"herr_mcp {mcp} > {MAX_MCP}")


# ---------------------------------------------------------------------------
# pesos: Δ% de la ventana de 5h ~ a·cache_lee + b·cache_escribe + c·entrada + d·salida
def _lecturas_semaforo(ruta: str | Path) -> list[dict]:
    """Lecturas del semáforo con t, pct5 y reset5, ordenadas por t. Solo cuenta lo de las últimas horas."""
    # También sirve el log del router: desde el 19-10 cada fila trae el pct5 que leyó del estado de la sesión, con
    # pct_t (cuándo se escribió ese estado). Varias filas leen la misma escritura: cuenta una vez.
    lecturas = {}
    for fila in _filas(ruta, 4000):
        t, pct5, reset5 = fila.get("pct_t", fila.get("t")), fila.get("pct5"), fila.get("reset5")
        if isinstance(t, str):
            t = _epoch_de_t(t)
        if isinstance(t, (int, float)) and isinstance(pct5, (int, float)) and reset5 is not None:
            lecturas.setdefault(float(t), {"t": float(t), "pct5": float(pct5), "reset5": reset5})
    return sorted(lecturas.values(), key=lambda x: x["t"])


def _intervalos(lecturas: list[dict]) -> list[tuple[float, float, float, float]]:
    """Cada par consecutivo con el mismo reset5 y un pct5 que no baja forma un intervalo (t0, t1, p0, p1)."""
    out = []
    for a, b in zip(lecturas, lecturas[1:]):
        if a["reset5"] == b["reset5"] and b["pct5"] >= a["pct5"]:
            out.append((a["t"], b["t"], a["pct5"], b["pct5"]))
    return out


def _epoch_de_t(texto: str) -> float | None:
    """Hora local del log ("YYYY-MM-DD HH:MM:SS") o de --desde ("YYYY-MM-DD HH:MM") -> epoch."""
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return time.mktime(time.strptime(str(texto), formato))
        except Exception:
            continue
    return None


def pesos(ruta_log: str | Path, ruta_semaforo: str | Path, desde: str | None = None) -> dict:
    """Pesos de cada tipo de token en el % de la ventana de 5h, por mínimos cuadrados sin término independiente.

    Solo cuentan las filas del log con destino "anthropic" y cache_lee presente; una fila sin esa clave hace inválido
    el intervalo donde cae (no se sabe si trajo caché). Con menos de 8 intervalos válidos no hay pesos (None).
    """
    nulo = {"lee": None, "escribe": None, "entrada": None, "salida": None, "n": 0, "r2": None}
    lecturas = _lecturas_semaforo(ruta_semaforo)
    if not lecturas:
        return nulo
    filas = []
    desde_epoch = _epoch_de_t(desde) if desde else None
    for fila in _filas(ruta_log, 4000):
        if fila.get("destino") != "anthropic":
            continue
        t = _epoch_de_t(fila.get("t"))
        if t is None or (desde_epoch is not None and t < desde_epoch):
            continue
        filas.append((t, fila))

    # Filas válidas y filas que rompen su intervalo (sin cache_lee no se puede saber su coste).
    # Las filas del log son pocas frente a los intervalos: se recorren en orden de t.
    filas.sort(key=lambda x: x[0])
    datos = []
    for (t0, t1, p0, p1) in _intervalos(lecturas):
        if desde_epoch is not None and t1 < desde_epoch:
            continue
        lee = escribe = entrada = salida = 0
        valido = True
        hay_filas = False
        for t, fila in filas:
            if t0 < t <= t1:
                hay_filas = True
                if "cache_lee" not in fila:
                    valido = False
                    break
                lee += fila.get("cache_lee") or 0
                escribe += fila.get("cache_escribe") or 0
                entrada += fila.get("tokens_in") or 0
                salida += fila.get("tokens_out") or 0
        if not valido or not hay_filas:
            continue
        datos.append((lee, escribe, entrada, salida, p1 - p0))
    n = len(datos)
    if n < 8:
        return dict(nulo, n=n)

    # Mínimos cuadrados sin término independiente. Cada columna se escala por su norma para que el
    # sistema no quede mal condicionado (lee ~ 1e5 y salida ~ 1e3: sin escalar, la eliminación de Gauss
    # pierde dígitos), y los pesos se vuelven a poner en su escala al final.
    cols = 4
    escala = [max(abs(v[i]) for v in datos) or 1.0 for i in range(cols)]
    X = [[v[i] / escala[i] for i in range(cols)] for v in datos]
    y = [v[cols] for v in datos]
    if not any(y):  # el % no se movió en ningún intervalo: no hay nada que repartir entre los tokens
        return dict(nulo, n=n)
    # Ecuaciones normales: (Xt·X) a = Xt·y
    XtX = [[sum(X[k][i] * X[k][j] for k in range(n)) for j in range(cols)] for i in range(cols)]
    Xty = [sum(X[k][i] * y[k] for k in range(n)) for i in range(cols)]
    a = _gauss(XtX, Xty)
    if a is None:
        return dict(nulo, n=n)
    # R² sin centrar: 1 − SSE/Σy²
    sse = sum((y[k] - sum(X[k][i] * a[i] for i in range(cols))) ** 2 for k in range(n))
    st = sum(v * v for v in y)
    r2 = 1.0 - sse / st if st > 0 else None
    return {"lee": a[0] / escala[0], "escribe": a[1] / escala[1],
            "entrada": a[2] / escala[2], "salida": a[3] / escala[3], "n": n, "r2": r2}


def _gauss(A: list[list[float]], b: list[float]) -> list[float] | None:
    """Eliminación de Gauss con pivoteo parcial. None si el sistema es singular."""
    m = len(b)
    M = [list(A[i]) + [b[i]] for i in range(m)]
    for col in range(m):
        piv = max(range(col, m), key=lambda r: abs(M[r][col]), default=col)
        if abs(M[piv][col]) < 1e-15:
            return None
        M[col], M[piv] = M[piv], M[col]
        for r in range(col + 1, m):
            f = M[r][col] / M[col][col]
            if f:
                for c in range(col, m + 1):
                    M[r][c] -= f * M[col][c]
    out = [0.0] * m
    for i in range(m - 1, -1, -1):
        s = M[i][m] - sum(M[i][j] * out[j] for j in range(i + 1, m))
        out[i] = s / M[i][i]
    return out


# ---------------------------------------------------------------------------
def _n(x: float | int | None) -> int:
    return int(round(x)) if x is not None else 0


def cmd_inicio(ruta_log: str | Path, exige: bool) -> int:
    fila = ultimo_inicio(ruta_log)
    if not fila:
        print("No hay ninguna primera petición con reparto en el log.")
        return 1
    r = fila["reparto"]
    mcp = sorted((r.get("herr_mcp") or {}).items(), key=lambda x: -x[1])
    mcp_total = sum(v for _, v in mcp)
    visible = r.get("sistema", 0) + r.get("mensajes", 0) + r.get("herr_propias", 0) + mcp_total
    print(f"Última primera petición: {fila.get('t', '?')}")
    print(f"  cache_escribe: {_n(fila.get('cache_escribe'))} tokens")
    print(f"  sistema:        {_n(r.get('sistema'))}")
    print(f"  mensajes:       {_n(r.get('mensajes'))}")
    print(f"  herr. propias: {_n(r.get('herr_propias'))}")
    for nombre, v in mcp:
        print(f"  mcp {nombre}: {' ' * max(0, 14 - len(nombre))}{_n(v)}")
    print(f"  diferidas:      {_n(r.get('n_diferidas'))} (otro {_n(r.get('est_diferidas'))} tokens fuera del contexto)")
    print(f"  total visible:  {_n(visible)} tokens (tope {MAX_VISIBLE})")
    if exige:
        try:
            exigir(fila)
        except AssertionError as e:
            print(f"NO CUMPLE: {e}", file=sys.stderr)
            return 1
        print("Cumple los topes.")
    return 0


def cmd_peso(ruta_log: str | Path, ruta_semaforo: str | Path, desde: str | None) -> int:
    if desde and _epoch_de_t(desde) is None:
        raise SystemExit(f'--desde «{desde}» no es una fecha: usa "YYYY-MM-DD HH:MM"')
    w = pesos(ruta_log, ruta_semaforo, desde)
    if w["lee"] is None:
        print(f"Sin pesos: {w['n']} intervalos válidos (hacen falta 8 y que el % se mueva en alguno).")
        return 1
    r2 = "—" if w["r2"] is None else f"{w['r2']:.3f}"
    # «puntos del % de 5h por millón de tokens»: el peso por token, por un millón, redondeado a 0,01.
    print(f"Pesos en puntos del % de 5h por millón de tokens (n={w['n']}, R²={r2}):")
    for clave, nombre in (("lee", "cache leído"), ("escribe", "cache escrito"),
                          ("entrada", "entrada"), ("salida", "salida")):
        print(f"  {nombre:<13} {w[clave] * 1e6:>8.2f}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description="Qué pesa el contexto y cuánto cuesta cada tipo de token")
    sub = ap.add_subparsers(dest="orden", required=True)
    pi = sub.add_parser("inicio", help="reparto de la última primera petición de una sesión")
    pi.add_argument("--exigir", action="store_true",
                    help="falla (código 1) si lo visible o las MCP pasan de sus topes")
    pi.add_argument("--log", default=str(RUTA_LOG_DEFECTO))
    pp = sub.add_parser("peso", help="pesos de cada tipo de token en el %% de 5h")
    pp.add_argument("--log", default=str(RUTA_LOG_DEFECTO))
    pp.add_argument("--semaforo", default=str(RUTA_SEMAFORO_DEFECTO))
    pp.add_argument("--desde", help='solo desde esta hora local, "YYYY-MM-DD HH:MM"', default=None)
    for flujo in (sys.stdout, sys.stderr):
        try:
            if not flujo.isatty():
                flujo.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = ap.parse_args()
    if args.orden == "inicio":
        sys.exit(cmd_inicio(args.log, args.exigir))
    sys.exit(cmd_peso(args.log, args.semaforo, args.desde))


if __name__ == "__main__":
    main()
