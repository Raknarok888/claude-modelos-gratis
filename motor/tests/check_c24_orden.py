#!/usr/bin/env python3
"""C24: el orden de los candidatos de un nivel (catalogo.json «config.orden»).

 a) con orden «fiable» (el valor por defecto) la primera petición del nivel va al primero de «niveles»;
 b) con orden «potencia» va al de mayor nota en la categoría del nivel (listas/potencia.json) aunque vaya el último
    en el catálogo;
 c) si ese responde 429, la petición sale por el siguiente por nota, que está en otro proveedor;
 d) un id «fb:*» de potencia.json nunca se intenta (no es una API), y un id que no esté en el nivel del catálogo
    tampoco entra;
 e) /_libre/estado trae «orden» y «cadena» (id, nota de la categoría del nivel y estado) con la lista viva ya ordenada;
 f) potencia.json ausente o roto: se sigue en orden fiable y se apunta en el log una sola vez; al volver a ser
    legible se relee por mtime.
Sin red: dos destinos falsos (dos proveedores). Imprime COMPROBADOS n; falla con assert."""
import json
import tempfile
import time
from pathlib import Path

import util

# Proveedores falsos: pa → dest_a, pb → dest_b. El id del modelo decide la respuesta del destino
# (util.DestinoFalso): lim-* da 429, el resto 200.
MODELOS = [
    ("p1", "pa", "ok-p1"), ("p2", "pb", "ok-p2"), ("p3", "pa", "ok-p3"),
    ("p4", "pb", "ok-p4"), ("p5", "pa", "ok-p5"),
    ("q1", "pa", "lim-q1"), ("q2", "pb", "ok-q2"), ("q3", "pa", "ok-q3"),
]
NIVELES = {"medio": ["p3", "p2", "p1", "p4", "p5"], "dificil": ["q3", "q2", "q1"]}

CATEGORIAS = ("codigo-agentes", "razonamiento", "conocimiento-general", "contexto-largo", "velocidad", "herramientas")


def nota(categoria: str, valor):
    return {c: (valor if c == categoria else None) for c in CATEGORIAS}


def potencia(contenido: dict) -> dict:
    """listas/potencia.json de prueba: notas por modelo y niveles ordenados por nota (como router/potencia.py)."""
    return {"fecha": "2026-10-23", "fuente": {}, "modelos": contenido.get("modelos", {}),
            "niveles": contenido.get("niveles", {})}


POT1 = potencia({
    "modelos": {
        "p1": {"notas": nota("conocimiento-general", 90)},
        "p2": {"notas": nota("conocimiento-general", 60)},
        "p3": {"notas": nota("conocimiento-general", 30)},
        "q1": {"notas": nota("razonamiento", 80)},
        "q2": {"notas": nota("razonamiento", 40)},
        "q3": {"notas": nota("razonamiento", 10)},
        "fb:alto": {"notas": nota("conocimiento-general", 99)},
        "extra": {"notas": nota("conocimiento-general", 99)},
    },
    "niveles": {"medio": ["fb:alto", "extra", "p1", "p2", "p3"], "dificil": ["q1", "q2", "q3"]},
})

POT2 = potencia({   # otra pasada: ahora el mejor es p2 (para probar la relectura por mtime)
    "modelos": dict(POT1["modelos"]),
    "niveles": {"medio": ["p2", "p1", "p3"], "dificil": ["q1", "q2", "q3"]},
})


def cat_de(dest_a, dest_b, config: dict) -> dict:
    cat = json.loads(json.dumps(util.CATALOGO_MINIMO))
    cat["config"].update(config)
    cat["proveedores"]["pa"] = {"url": dest_a.url, "auth": "xapikey", "clave": {"claves_json": "falso"}}
    cat["proveedores"]["pb"] = {"url": dest_b.url, "auth": "xapikey", "clave": {"claves_json": "falso"}}
    for alias, prov, ident in MODELOS:
        cat["modelos"][alias] = {"proveedor": prov, "id": ident, "ctx": 0, "razona": True}
    cat["niveles"].update(NIVELES)
    return cat


def pedidos(dest, desde: int) -> list[str]:
    return [p["modelo"] for p in dest.peticiones[desde:]]


def estado(r) -> dict:
    return json.loads(util.http(r.url + "/_libre/estado")[2])


def main() -> None:
    n = 0
    dest_a = util.DestinoFalso()
    dest_b = util.DestinoFalso()
    tmp_pot = Path(tempfile.mkdtemp(prefix="ml_c24_pot_"))
    ruta_pot = tmp_pot / "potencia.json"
    try:
        ruta_pot.write_text(json.dumps(POT1), encoding="utf-8")

        # a. orden fiable (valor por defecto y explícito): la primera petición del nivel va al primero de «niveles»
        cat = cat_de(dest_a, dest_b, {"orden": "fiable"})
        with util.router(cat, claves={"falso": "k"}, entorno={"MODELOS_LIBRES_POTENCIA": str(ruta_pot)}) as r:
            est = estado(r)
            assert est["orden"] == "fiable", est.get("orden")
            assert [f["id"] for f in est["cadena"]["medio"]] == NIVELES["medio"], est["cadena"].get("medio")
            antes_a, antes_b = len(dest_a.peticiones), len(dest_b.peticiones)
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "p3", (st, cab, cuerpo[:200])
            assert pedidos(dest_a, antes_a) == ["ok-p3"] and not pedidos(dest_b, antes_b), dest_a.peticiones[antes_a:]
            n += 1

        # b-f con orden «potencia»
        cat = cat_de(dest_a, dest_b, {"orden": "potencia"})
        cat["lista_negra"] = {"p5": {"motivo": "prueba", "desde": "2026-10-22"}}
        with util.router(cat, claves={"falso": "k"}, entorno={"MODELOS_LIBRES_POTENCIA": str(ruta_pot)}) as r:
            # b. va al de mayor nota (p1, 90) aunque sea el penúltimo del catálogo
            antes_a, antes_b = len(dest_a.peticiones), len(dest_b.peticiones)
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "p1", (st, cab, cuerpo[:200])
            assert pedidos(dest_a, antes_a) == ["ok-p1"] and not pedidos(dest_b, antes_b), dest_a.peticiones[antes_a:]
            n += 1

            # c. p1-hermano de mayor nota en otro nivel responde 429: sale por el siguiente por nota (otro proveedor)
            antes_a, antes_b = len(dest_a.peticiones), len(dest_b.peticiones)
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/dificil"))
            assert st == 200 and cab["x-libre-modelo"] == "q2", (st, cab, cuerpo[:200])
            assert pedidos(dest_a, antes_a) == ["lim-q1"], dest_a.peticiones[antes_a:]
            assert pedidos(dest_b, antes_b) == ["ok-q2"], dest_b.peticiones[antes_b:]
            n += 1

            # d. los «fb:*» de potencia.json y los ids fuera del nivel («extra») nunca se intentan
            todos = [p["modelo"] for p in dest_a.peticiones + dest_b.peticiones]
            assert not any(m.startswith("fb:") for m in todos) and "extra" not in todos, todos
            n += 1

            # e. /_libre/estado: «orden» y «cadena» con la lista viva ya ordenada, notas y estados
            est = estado(r)
            assert est["orden"] == "potencia", est.get("orden")
            cad = est["cadena"]["medio"]
            assert [(f["id"], f["nota"]) for f in cad] == [("p1", 90), ("p2", 60), ("p3", 30), ("p4", None),
                                                           ("p5", None)], cad
            estados = {f["id"]: f["estado"] for f in cad}
            assert estados["p1"] == "listo" and estados["p5"] == "vetado", estados
            edif = {f["id"]: f["estado"] for f in est["cadena"]["dificil"]}
            assert edif["q1"] == "enfriado" and edif["q2"] == "listo", edif
            n += 1

            # e2. 8 fallos de q1 y sale en cuarentena: la cadena lo enseña
            for _ in range(8):
                st, _, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/q1"))
                assert st in (429, 400), st
            edif = {f["id"]: f["estado"] for f in estado(r)["cadena"]["dificil"]}
            assert edif["q1"] == "cuarentena", edif
            n += 1

            # f1. potencia.json roto: se sigue en fiable y se apunta en el log UNA vez
            time.sleep(0.02)
            ruta_pot.write_text("{ roto", encoding="utf-8")
            est = estado(r)
            assert est["orden"] == "fiable", est.get("orden")
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "p3", (st, cab)
            assert len([x for x in r.log() if x.get("evento") == "orden-fiable"]) == 1, r.log()
            estado(r)
            assert len([x for x in r.log() if x.get("evento") == "orden-fiable"]) == 1, r.log()
            n += 1

            # f2. potencia.json vuelve a ser legible (otro orden): se relee por mtime y se aplica
            time.sleep(0.02)
            ruta_pot.write_text(json.dumps(POT2), encoding="utf-8")
            est = estado(r)
            assert est["orden"] == "potencia" and [f["id"] for f in est["cadena"]["medio"][:3]] == ["p2", "p1", "p3"], \
                (est.get("orden"), est["cadena"]["medio"])
            antes_a, antes_b = len(dest_a.peticiones), len(dest_b.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "p2", (st, cab)
            assert pedidos(dest_b, antes_b) == ["ok-p2"] and not pedidos(dest_a, antes_a), dest_b.peticiones[antes_b:]
            n += 1

        # f3. potencia.json ausente del todo: fiable (y el aviso en el log una sola vez)
        cat = cat_de(dest_a, dest_b, {"orden": "potencia"})
        with util.router(cat, claves={"falso": "k"}, entorno={"MODELOS_LIBRES_POTENCIA": str(tmp_pot / "no_existe.json")}) as r:
            est = estado(r)
            assert est["orden"] == "fiable", est.get("orden")
            antes_a, antes_b = len(dest_a.peticiones), len(dest_b.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "p3", (st, cab)
            assert pedidos(dest_a, antes_a) == ["ok-p3"] and not pedidos(dest_b, antes_b), dest_a.peticiones[antes_a:]
            assert len([x for x in r.log() if x.get("evento") == "orden-fiable"]) == 1, r.log()
            n += 1
    finally:
        dest_a.cerrar()
        dest_b.cerrar()
        import shutil
        shutil.rmtree(tmp_pot, ignore_errors=True)
    print(f"COMPROBADOS {n}")
    assert n == 9, n


if __name__ == "__main__":
    main()
