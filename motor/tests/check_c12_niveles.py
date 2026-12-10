#!/usr/bin/env python3
"""C12: niveles nuevos (codigo, razonar, investigar) en el router vivo.
1. GET /_libre/estado: la clave "niveles" trae codigo, razonar e investigar, además de dificil, medio y rapido.
   Cada uno de los tres nuevos tiene 3 filas o más con clave true.
2. Para cada alias de esos tres niveles, el alias existe en la clave "modelos" de catalogo.json,
   y los niveles viejos siguen teniendo los mismos alias que hoy.
3. Una petición real y barata: POST /v1/messages con {"model":"libre/codigo","max_tokens":300,
   "messages":[{"role":"user","content":"Responde solo: OK"}]}.
   Debe dar 200, la cabecera x-libre-nivel debe ser "codigo" y x-libre-modelo debe ser uno de los alias del nivel codigo.
Imprime COMPROBADOS n; falla con assert."""
import json
import urllib.request

import util

ROUTER_URL = "http://127.0.0.1:8795"


def main() -> None:
    n = 0
    # 1. GET /_libre/estado: niveles nuevos con 3+ filas con clave=true
    try:
        with urllib.request.urlopen(ROUTER_URL + "/_libre/estado", timeout=4) as r:
            estado = json.loads(r.read())
    except Exception as e:
        raise AssertionError(f"router no responde en {ROUTER_URL}: {type(e).__name__} {e}") from e

    niveles = estado.get("niveles", {})
    assert "codigo" in niveles, f"falta nivel codigo: {list(niveles)}"
    assert "razonar" in niveles, f"falta nivel razonar: {list(niveles)}"
    assert "investigar" in niveles, f"falta nivel investigar: {list(niveles)}"
    assert "dificil" in niveles, f"falta nivel dificil: {list(niveles)}"
    assert "medio" in niveles, f"falta nivel medio: {list(niveles)}"
    assert "rapido" in niveles, f"falta nivel rapido: {list(niveles)}"
    n += 1

    # Cada nivel nuevo tiene 3+ filas con clave=true
    for nivel in ("codigo", "razonar", "investigar"):
        filas = niveles[nivel]
        con_clave = [f for f in filas if f.get("clave") is True]
        assert len(con_clave) >= 3, f"{nivel} tiene {len(con_clave)} con clave=true (se esperan >=3): {[f['alias'] for f in con_clave]}"
    n += 1

    # 2. Los aliases de los niveles nuevos existen en catalogo.json
    with open(util.RAIZ / "catalogo.json", encoding="utf-8") as f:
        catalogo = json.load(f)

    modelos = catalogo.get("modelos", {})
    for nivel in ("codigo", "razonar", "investigar"):
        for fila in niveles[nivel]:
            alias = fila["alias"]
            assert alias in modelos, f"alias {alias} de nivel {nivel} no está en catalogo.json/modelos"
    n += 1

    # Los niveles viejos mantienen sus aliases
    aliases_viejos = {
        "dificil": ["glm53-nvidia", "nemotron-ultra-nvidia", "qwen35-397b-ovh", "dots3-note"],
        "medio": ["glm53-nvidia", "nemotron-ultra-nvidia", "gemini35-flash-lite", "qwen36-27b-ovh"],
        "rapido": ["gemini35-flash-lite", "nemotron-ultra-nvidia", "glm53-nvidia"],  # 25-10: sin los que fallan (Ollama, GLM-4.7-Flash, Gemini 3.8)
    }
    for nivel, esperados in aliases_viejos.items():
        actuales = [f["alias"] for f in niveles[nivel]]
        for esp in esperados:
            assert esp in actuales, f"falta {esp} en nivel {nivel}: {actuales}"
    n += 1

    # 3. Petición real a libre/codigo
    cuerpo = {"model": "libre/codigo", "max_tokens": 300, "messages": [{"role": "user", "content": "Responde solo: OK"}]}
    st, cab, cu = util.http(ROUTER_URL + "/v1/messages", cuerpo)
    assert st == 200, f"status {st} != 200: {cu[:200]}"
    assert cab.get("x-libre-nivel") == "codigo", f"x-libre-nivel={cab.get('x-libre-nivel')} != codigo"
    modelo_servido = cab.get("x-libre-modelo")
    assert modelo_servido in [f["alias"] for f in niveles["codigo"]], f"x-libre-modelo={modelo_servido} no está en nivel codigo"
    n += 1

    print("COMPROBADOS", n)


if __name__ == "__main__":
    main()