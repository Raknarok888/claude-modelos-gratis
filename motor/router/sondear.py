#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sondeo en vivo del catálogo: a cada modelo le pide una respuesta mínima y una llamada a herramienta,
llamando directamente al proveedor (no pasa por el router). Guarda ~/.modelos-libres/sondeo.json, que el
panel puede enseñar como «comprobado hoy».

  python router/sondear.py                  todos los modelos de los niveles
  python router/sondear.py --nivel dificil  solo ese nivel
  python router/sondear.py --solo a,b       solo esos alias
  python router/sondear.py --catalogo ruta  otro catálogo

Nunca muestra ni guarda claves: los textos de error se limpian antes de imprimirse.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import router as R  # noqa: E402

TOOL = [{"name": "clima", "description": "Devuelve el tiempo de una ciudad",
         "input_schema": {"type": "object", "properties": {"ciudad": {"type": "string"}}, "required": ["ciudad"]}}]


def limpiar(t: str, largo: int = 110) -> str:
    return " ".join(re.sub(r"[A-Za-z0-9_\-]{24,}", "<x>", t).split())[:largo]


def llamar(prov: dict, clave: str, cand: dict, cuerpo: dict, timeout: float = 90):
    datos = json.dumps(R.adaptar(cuerpo, cand, prov), ensure_ascii=False).encode("utf-8")
    t0 = time.time()
    try:
        conn, resp = R.abrir(prov["url"], R.cabeceras_destino(prov, clave), datos, timeout)
        texto = resp.read().decode("utf-8", "replace")
        status = resp.status
        conn.close()
    except Exception as e:  # red, DNS, timeout
        return 0, type(e).__name__, int((time.time() - t0) * 1000)
    return status, texto, int((time.time() - t0) * 1000)


def clasificar(status: int) -> str:
    if status == 200:
        return "ok"
    if status == 429:
        return "limitado"
    if status in (401, 402, 403):
        return "sin-acceso"
    if status in (404, 410):
        return "retirado"
    return "error"


def sondear(alias: str, cand: dict, prov: dict, clave: str) -> dict:
    simple = {"model": cand["id"], "max_tokens": 300, "messages": [{"role": "user", "content": "Responde solo con la palabra OK."}]}
    st, tx, ms = llamar(prov, clave, dict(cand, alias=alias), simple)
    if st == 429:
        time.sleep(4)
        st, tx, ms = llamar(prov, clave, dict(cand, alias=alias), simple)
    res = {"estado": clasificar(st), "http": st, "ms": ms, "herramientas": None, "detalle": ""}
    if st != 200:
        res["detalle"] = limpiar(tx)
        return res
    herr = {"model": cand["id"], "max_tokens": 400, "tools": TOOL,
            "messages": [{"role": "user", "content": "Usa la herramienta clima para ver el tiempo en Madrid."}]}
    st2, tx2, ms2 = llamar(prov, clave, dict(cand, alias=alias), herr)
    if st2 == 429:
        time.sleep(4)
        st2, tx2, ms2 = llamar(prov, clave, dict(cand, alias=alias), herr)
    if st2 == 200:
        try:
            bloques = json.loads(tx2).get("content") or []
            res["herramientas"] = any(b.get("type") == "tool_use" and b.get("name") == "clima" for b in bloques)
        except Exception:
            res["herramientas"] = False
    else:
        res["detalle"] = f"con herramienta: {st2} {limpiar(tx2, 80)}"
    res["ms_herramienta"] = ms2
    return res


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalogo", default=str(Path(__file__).resolve().parent.parent / "catalogo.json"))
    ap.add_argument("--nivel")
    ap.add_argument("--solo")
    args = ap.parse_args()
    cat = json.loads(Path(args.catalogo).read_text(encoding="utf-8"))
    if args.solo:
        aliases = [a.strip() for a in args.solo.split(",") if a.strip()]
    elif args.nivel:
        aliases = list(cat["niveles"].get(args.nivel, []))
    else:
        aliases = list(dict.fromkeys(a for lista in cat["niveles"].values() for a in lista))
    salida: dict[str, dict] = {}
    print(f"{'alias':26} {'proveedor':11} {'respuesta':10} {'herramientas':13} detalle")
    for alias in aliases:
        cand = cat["modelos"].get(alias)
        if not cand:
            print(f"{alias:26} (no está en el catálogo)")
            continue
        prov = cat["proveedores"].get(cand["proveedor"], {})
        clave = R.obtener_clave(prov.get("clave"))
        if not clave:
            r = {"estado": "sin-clave", "http": 0, "ms": 0, "herramientas": None, "detalle": "no hay clave para este proveedor"}
        else:
            r = sondear(alias, cand, prov, clave)
            time.sleep(1.0)
        r["proveedor"] = cand["proveedor"]
        salida[alias] = r
        herr = {True: "sí", False: "NO", None: "—"}[r["herramientas"]]
        print(f"{alias:26} {cand['proveedor']:11} {r['estado']:10} {herr:13} {r['detalle']}")
    R.HOME_LIBRE.mkdir(parents=True, exist_ok=True)
    (R.HOME_LIBRE / "sondeo.json").write_text(
        json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "modelos": salida}, ensure_ascii=False, indent=1), encoding="utf-8")
    buenos = [a for a, r in salida.items() if r["estado"] == "ok" and r["herramientas"]]
    print(f"\nlistos con herramientas: {len(buenos)}/{len(salida)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
