#!/usr/bin/env python3
"""C26: en claude-libre, /model lista solo modelos gratis y elegir uno no toca el Claude normal.

- filas_picker: una fila «Automático» (libre/auto) y una por modelo gratis usable del catálogo; nada de Anthropic,
  nada vetado, nada sin clave.
- orden_libre: pasa el lineup con --settings (replaceBuiltInOptions) y arranca con libre/auto si no se pide modelo.
- Guardian: /model guarda la elección en ~/.claude/settings.json; el guardián la devuelve a su valor y la recuerda
  solo para claude-libre.

Sin red ni modelos. Imprime COMPROBADOS n; falla con assert."""
import importlib.util
import json
import tempfile
from pathlib import Path

import util

spec = importlib.util.spec_from_file_location("claude_libre", util.RAIZ / "lanzador" / "claude_libre.py")
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)

CAT = {
    "lista_negra": {"vetado-cat": "da 500"},
    "modelos": {
        "qwen-ovh": {"proveedor": "ovh", "id": "Qwen3.5", "ctx": 262144},
        "gemini-lite": {"proveedor": "gemini", "id": "gemini-3.5-flash-lite", "ctx": 1048576},
        "sin-clave": {"proveedor": "nvidia", "id": "x", "ctx": 128000},
        "vetado-cat": {"proveedor": "nvidia", "id": "y", "ctx": 128000},
        "vetado-router": {"proveedor": "nvidia", "id": "z", "ctx": 128000},
        "claude-respaldo": {"proveedor": "anthropic", "id": "claude-sonnet-5-5", "ctx": 200000},
    },
    "niveles": {"dificil": ["qwen-ovh", "gemini-lite"], "rapido": ["gemini-lite"]},
}
ESTADO = {"niveles": {"dificil": [
    {"alias": "qwen-ovh", "clave": True, "vetado": None, "cuarentena_hasta": "11:39"},
    {"alias": "gemini-lite", "clave": True, "vetado": None, "cuarentena_hasta": None},
    {"alias": "sin-clave", "clave": False, "vetado": None, "cuarentena_hasta": None},
    {"alias": "vetado-router", "clave": True, "vetado": "lista negra", "cuarentena_hasta": None},
]}}


def leer(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def escribir(ruta: Path, d: dict) -> None:
    ruta.write_text(json.dumps(d, indent=2), encoding="utf-8")


def main() -> None:
    n = 0
    filas = cl.filas_picker(CAT, ESTADO)
    ids = [f["model"] for f in filas]
    assert ids[0] == "libre/auto", ids
    assert set(ids) == {"libre/auto", "libre/qwen-ovh", "libre/gemini-lite"}, ids
    n += 1
    assert all(f.get("label") and f.get("description") for f in filas), filas
    assert "cuarentena" in next(f for f in filas if f["model"] == "libre/qwen-ovh")["description"]
    n += 1
    # sin estado del router (router recién arrancado o sin respuesta) se listan los del catálogo, menos vetados y Anthropic
    assert {f["model"] for f in cl.filas_picker(CAT, None)} == {"libre/auto", "libre/qwen-ovh", "libre/gemini-lite",
                                                                 "libre/sin-clave", "libre/vetado-router"}
    n += 1

    orden = cl.orden_libre("claude.exe", ["-p", "hola"], filas, "libre/auto")
    ajustes = json.loads(orden[orden.index("--settings") + 1])
    assert ajustes["modelPicker"] == {"replaceBuiltInOptions": True, "options": filas}, ajustes
    assert orden[orden.index("--model") + 1] == "libre/auto", orden
    assert orden[0] == "claude.exe" and orden[-2:] == ["-p", "hola"], orden
    n += 1
    propio = cl.orden_libre("claude.exe", ["--model", "libre/qwen-ovh", "--settings", "{}"], filas, "libre/auto")
    assert propio.count("--model") == 1 and propio.count("--settings") == 1, propio
    n += 1
    assert cl.entorno_libre({"PATH": "x"})["ANTHROPIC_DEFAULT_MODEL"] == "libre/auto"
    n += 1

    tmp = Path(tempfile.mkdtemp(prefix="ml_c26_"))
    casa = tmp / "casa"
    casa.mkdir()
    ajustes_usuario = tmp / "settings.json"

    # 1) elegir un modelo gratis en /model: el Claude normal vuelve a «opus» y claude-libre recuerda la elección
    escribir(ajustes_usuario, {"model": "opus", "theme": "dark"})
    g = cl.Guardian(ajustes_usuario, casa)
    escribir(ajustes_usuario, {"model": "libre/qwen-ovh", "theme": "dark"})
    g.revisar()
    assert leer(ajustes_usuario) == {"model": "opus", "theme": "dark"}, leer(ajustes_usuario)
    assert cl.modelo_inicial(casa, filas) == "libre/qwen-ovh"
    n += 1

    # 2) un cambio del Claude normal (no libre/) se respeta y pasa a ser el valor bueno
    escribir(ajustes_usuario, {"model": "sonnet", "theme": "dark"})
    g.revisar()
    assert leer(ajustes_usuario)["model"] == "sonnet"
    escribir(ajustes_usuario, {"model": "libre/gemini-lite", "theme": "dark"})
    g.revisar()
    assert leer(ajustes_usuario)["model"] == "sonnet", leer(ajustes_usuario)
    n += 1

    # 3) elegir «Default» en claude-libre borra la clave: vuelve el valor bueno y se olvida la elección
    escribir(ajustes_usuario, {"theme": "dark"})
    g.revisar()
    assert leer(ajustes_usuario) == {"model": "sonnet", "theme": "dark"}, leer(ajustes_usuario)
    assert cl.modelo_inicial(casa, filas) == "libre/auto"
    n += 1

    # 4) si antes no había modelo, el guardián quita el libre/ en vez de inventar uno
    escribir(ajustes_usuario, {"theme": "dark"})
    g2 = cl.Guardian(ajustes_usuario, casa)
    escribir(ajustes_usuario, {"model": "libre/qwen-ovh", "theme": "dark"})
    g2.revisar()
    assert leer(ajustes_usuario) == {"theme": "dark"}, leer(ajustes_usuario)
    n += 1

    # 5) un libre/ que quedó de un cierre a lo bruto se limpia al arrancar
    escribir(ajustes_usuario, {"model": "libre/qwen-ovh"})
    cl.Guardian(ajustes_usuario, casa).revisar()
    assert "model" not in leer(ajustes_usuario), leer(ajustes_usuario)
    n += 1

    # 6) sin archivo de ajustes no falla ni lo crea
    falta = tmp / "no-existe.json"
    cl.Guardian(falta, casa).revisar()
    assert not falta.exists()
    n += 1

    # 7) una elección recordada que ya no está en la lista vuelve a Automático
    (casa / "modelo_free.txt").write_text("libre/ya-no-existe", encoding="utf-8")
    assert cl.modelo_inicial(casa, filas) == "libre/auto"
    n += 1

    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()
