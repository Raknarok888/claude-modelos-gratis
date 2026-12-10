#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Informe de fallos por modelo, sacado de peticiones.jsonl (solo las peticiones del modo libre).

    python router/fallos.py [--dias 3] [--json]

Por modelo: intentos, ok, % de fallo, causa principal, tiempo perdido estimado y estado (lista negra manual del
catálogo / cuarentena hasta HH:MM que guarda el router en estado.json / sano).

Cómo se cuenta (igual que la cuarentena del router):
- un intento fallido es cada par de «intentos» de una fila, salvo los que no llegan a llamar al modelo (contexto,
  contexto400, sin-clave, sin-proveedor); el destino de una fila cuenta como ok si status es 200 y como fallo si es
  «cortado».
- tiempo perdido: si el intento trae su ms (tercer elemento, desde el 22-10) se usa tal cual; en una fila fallida sin
  ms, el ms de la fila se reparte a partes iguales entre sus intentos; en una fila que acabó bien, el intento fallido
  sin ms vale la mediana de ese modelo y esa causa en las filas fallidas (0 si no hay ninguna). Un stream cortado
  pierde el ms de su fila.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOME_LIBRE = Path(os.environ.get("MODELOS_LIBRES_HOME") or (Path.home() / ".modelos-libres"))
NO_ES_INTENTO = {"contexto", "contexto400", "sin-clave", "sin-proveedor"}


def leer_log(ruta: Path, dias: float) -> list[dict]:
    limite = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - dias * 86400))
    filas = []
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"libre"' not in linea:
                    continue
                try:
                    d = json.loads(linea)
                except Exception:
                    continue
                if isinstance(d, dict) and d.get("modo") == "libre" and str(d.get("t", "")) >= limite:
                    filas.append(d)
    except FileNotFoundError:
        pass
    return filas


def calcular(filas: list[dict], negra: dict, cuarentena: dict, ahora: float | None = None) -> list[dict]:
    ahora = time.time() if ahora is None else ahora
    eventos = []   # (alias, ok, causa, ms o None, «estimar»)
    medidas = defaultdict(list)   # (alias, causa) -> ms atribuidos en filas fallidas
    for d in filas:
        intentos = [it for it in (d.get("intentos") or []) if isinstance(it, list) and len(it) >= 2]
        reales = [it for it in intentos if it[1] not in NO_ES_INTENTO]
        fallida = not d.get("destino")
        sin_ms = [it for it in reales if len(it) < 3]
        con_ms = sum(float(it[2] or 0) for it in reales if len(it) >= 3)
        reparto = max(0.0, float(d.get("ms") or 0) - con_ms) / len(sin_ms) if (fallida and sin_ms) else None
        for it in reales:
            alias, causa = str(it[0]), str(it[1])
            if len(it) >= 3:
                ms = float(it[2] or 0)
            elif reparto is not None:
                ms = reparto
            else:
                ms = None   # fila que acabó bien: se estima con la mediana
            if fallida and ms is not None:
                medidas[(alias, causa)].append(ms)
            eventos.append((alias, False, causa, ms))
        if d.get("destino"):
            if d.get("status") == 200:
                eventos.append((d["destino"], True, "ok", 0.0))
            elif d.get("status") == "cortado":
                eventos.append((d["destino"], False, "cortado", float(d.get("ms") or 0)))
    por = defaultdict(lambda: {"intentos": 0, "ok": 0, "causas": Counter(), "perdido_ms": 0.0})
    for alias, ok, causa, ms in eventos:
        m = por[alias]
        m["intentos"] += 1
        if ok:
            m["ok"] += 1
            continue
        m["causas"][causa] += 1
        if ms is None:
            ms = statistics.median(medidas[(alias, causa)]) if medidas.get((alias, causa)) else 0.0
        m["perdido_ms"] += ms
    salida = []
    for alias, m in por.items():
        fallos = m["intentos"] - m["ok"]
        if alias in negra:
            estado = "lista negra manual"
        elif alias in cuarentena:
            h = float(cuarentena[alias].get("hasta") or 0)
            estado = ("cuarentena hasta " + time.strftime("%H:%M", time.localtime(h))) if h > ahora \
                else "cuarentena (prueba pendiente)"
        else:
            estado = "sano"
        salida.append({"modelo": alias, "intentos": m["intentos"], "ok": m["ok"],
                       "pct_fallo": round(100.0 * fallos / m["intentos"], 1) if m["intentos"] else 0.0,
                       "causa": m["causas"].most_common(1)[0][0] if m["causas"] else "-",
                       "perdido_s": round(m["perdido_ms"] / 1000.0, 2), "estado": estado})
    salida.sort(key=lambda x: (-x["perdido_s"], -x["pct_fallo"], x["modelo"]))
    return salida


def tabla(salida: list[dict], filas: list[dict], dias: float) -> str:
    fallidas = [d for d in filas if not d.get("destino")]
    perdido = sum(float(d.get("ms") or 0) for d in fallidas) / 60000.0
    lineas = [f"Últimos {dias:g} días · {len(filas)} peticiones libres · {len(fallidas)} fallidas "
              f"({perdido:.0f} min en las fallidas)", ""]
    ancho = max([len("modelo")] + [len(x["modelo"]) for x in salida])
    cab = f"{'modelo':<{ancho}}  {'intentos':>8}  {'ok':>6}  {'%fallo':>6}  {'causa':<24}  {'perdido':>9}  estado"
    lineas += [cab, "-" * len(cab)]
    for x in salida:
        p = x["perdido_s"]
        perd = f"{p / 60:.1f} min" if p >= 60 else f"{p:.1f} s"
        lineas.append(f"{x['modelo']:<{ancho}}  {x['intentos']:>8}  {x['ok']:>6}  {x['pct_fallo']:>6.1f}  "
                      f"{x['causa'][:24]:<24}  {perd:>9}  {x['estado']}")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fallos por modelo del router de modelos libres")
    ap.add_argument("--dias", type=float, default=3)
    ap.add_argument("--json", action="store_true", help="salida en JSON (una lista de filas)")
    ap.add_argument("--log", default=str(HOME_LIBRE / "peticiones.jsonl"))
    ap.add_argument("--catalogo", default=str(RAIZ / "catalogo.json"))
    ap.add_argument("--estado", default=str(HOME_LIBRE / "estado.json"))
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    def cargar(ruta: str) -> dict:
        try:
            d = json.loads(Path(ruta).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    negra = cargar(a.catalogo).get("lista_negra") or {}
    cuarentena = cargar(a.estado).get("cuarentena") or {}
    filas = leer_log(Path(a.log), a.dias)
    salida = calcular(filas, negra, cuarentena)
    print(json.dumps(salida, ensure_ascii=False, indent=1) if a.json else tabla(salida, filas, a.dias))
    return 0


if __name__ == "__main__":
    sys.exit(main())
