#!/usr/bin/env python3
"""C5: catalogo.json y listas/ con al menos 8 listas por categoría de mejor a peor, cada una con fuente y
fecha, filas ordenadas, y la lista aparte de modelos que necesitan una clave que el usuario no tiene.
Imprime COMPROBADOS n; falla con assert (el mensaje dice qué fila o archivo falla)."""
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LISTAS = RAIZ / "listas"
FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}")


def cargar(ruta: Path):
    assert ruta.exists(), f"falta {ruta.relative_to(RAIZ)}"
    return json.loads(ruta.read_text(encoding="utf-8"))


def main() -> None:
    n = 0
    cat = cargar(LISTAS / "categorias.json")
    cats = cat["categorias"]
    assert len(cats) >= 8, f"solo {len(cats)} categorías (mínimo 8)"
    n += 1

    ids = set()
    con_gratis = 0
    for c in cats:
        cid = c.get("id")
        assert cid and cid not in ids, f"id repetido o vacío: {cid!r}"
        ids.add(cid)
        assert c.get("titulo") and c.get("para_que_sirve"), f"{cid}: falta título o para_que_sirve"
        assert str(c.get("fuente_url", "")).startswith("http"), f"{cid}: sin fuente_url"
        assert FECHA.match(str(c.get("fecha_dato", ""))), f"{cid}: sin fecha_dato AAAA-MM-DD"
        assert isinstance(c.get("independiente"), bool), f"{cid}: falta independiente (true/false)"
        filas = c.get("filas") or []
        assert len(filas) >= 5, f"{cid}: solo {len(filas)} filas (mínimo 5)"
        puestos = [f.get("puesto") for f in filas]
        assert puestos == list(range(1, len(filas) + 1)), f"{cid}: puestos no van de 1 a {len(filas)} sin saltos: {puestos}"
        for f in filas:
            assert f.get("modelo"), f"{cid}: fila {f.get('puesto')} sin modelo"
            assert "puntuacion" in f and str(f["puntuacion"]).strip(), f"{cid}: {f['modelo']} sin puntuación"
            for g in f.get("gratis_ahora") or []:
                assert g.get("via") and g.get("id"), f"{cid}: {f['modelo']} gratis_ahora sin via o id"
        if any(f.get("gratis_ahora") for f in filas):
            con_gratis += 1
        assert (LISTAS / f"{cid}.md").exists(), f"falta listas/{cid}.md (la versión legible)"
    n += 1
    assert con_gratis >= 6, f"solo {con_gratis} categorías tienen modelos gratis marcados (mínimo 6)"
    n += 1

    assert (LISTAS / "README.md").exists(), "falta listas/README.md (el índice)"
    n += 1

    sin = cargar(LISTAS / "sin_api.json")
    assert sin.get("tengo"), "sin_api.json: falta la lista 'tengo' (lo que el usuario ya puede usar)"
    assert len(sin.get("faltan") or []) >= 6, "sin_api.json: menos de 6 proveedores en 'faltan'"
    for p in sin["faltan"]:
        nombre = p.get("proveedor")
        assert nombre, "un proveedor de 'faltan' sin nombre"
        assert str(p.get("url", "")).startswith("http"), f"{nombre}: sin url"
        assert FECHA.match(str(p.get("fecha_consulta", ""))), f"{nombre}: sin fecha_consulta"
        assert p.get("modelos"), f"{nombre}: sin modelos"
        assert p.get("registro"), f"{nombre}: sin cómo conseguir la clave"
    assert (LISTAS / "sin_api.md").exists(), "falta listas/sin_api.md"
    n += 1

    catalogo = cargar(RAIZ / "catalogo.json")
    assert catalogo.get("version", 0) >= 2, "catalogo.json sigue siendo la semilla (version < 2)"
    for nivel in ("dificil", "medio", "rapido"):
        lista = catalogo["niveles"].get(nivel) or []
        assert len(lista) >= 3, f"nivel {nivel}: menos de 3 modelos"
        for alias in lista:
            m = catalogo["modelos"].get(alias)
            assert m, f"nivel {nivel}: {alias} no está en modelos"
            assert m["proveedor"] in catalogo["proveedores"], f"{alias}: proveedor desconocido"
            assert m.get("fuente"), f"{alias}: sin 'fuente' que justifique su puesto"
    n += 1
    print(f"COMPROBADOS {n} · categorías: {len(cats)} · con gratis: {con_gratis} · faltan: {len(sin['faltan'])}")


if __name__ == "__main__":
    main()
