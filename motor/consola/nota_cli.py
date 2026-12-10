#!/usr/bin/env python3
"""Nota de herramientas cli-anything ya instaladas, compartida por oc.py y fb.py.

nota_cli(texto, cwd) -> '' o la nota (copia el SKILL.md a <cwd>/.free/). Nunca lanza.
con_nota(texto, cwd) -> texto tal cual, o texto + 2 saltos + nota.
Raíz del hub: variable CLI_HUB_RAIZ (por defecto __HOME__/cli-anything).
"""
import json
import os
import re
import shutil
from pathlib import Path

RAIZ_DEFECTO = "__HOME__/cli-anything"
MAX_HARNESS = 3
CABECERA = "Herramienta ya instalada para esta tarea (úsala en vez de instalar otra cosa):"


def _raiz() -> Path:
    return Path(os.environ.get("CLI_HUB_RAIZ") or RAIZ_DEFECTO)


def _harness(raiz: Path):
    """[(nombre, exe, skill)] de los harness instalados, ordenados por nombre."""
    scripts = raiz / ".venv" / "Scripts"
    salida = []
    if not scripts.is_dir():
        return salida
    for exe in sorted(scripts.glob("cli-anything-*.exe")):
        nombre = exe.stem[len("cli-anything-"):]
        skill = (raiz / ".venv" / "Lib" / "site-packages" / "cli_anything" / nombre.replace("-", "_") / "skills" / "SKILL.md")
        if nombre and skill.is_file():
            salida.append((nombre, exe, skill))
    return salida


def _pistas(raiz: Path) -> dict:
    try:
        datos = json.loads((raiz / "pistas.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(datos, dict):
        return {}
    return {k: [a for a in v if isinstance(a, str) and a.strip()] for k, v in datos.items()
            if isinstance(k, str) and isinstance(v, list)}


def _aparece(palabra: str, texto: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(palabra.strip()) + r"(?!\w)", texto, re.IGNORECASE) is not None


def nota_cli(texto, cwd) -> str:
    try:
        if not isinstance(texto, str) or not texto:
            return ""
        raiz = _raiz()
        pistas = _pistas(raiz)
        lineas = []
        for nombre, exe, skill in _harness(raiz):
            if len(lineas) >= MAX_HARNESS:
                break
            if "cli-anything-" + nombre in texto.lower():
                continue
            if not any(_aparece(p, texto) for p in [nombre, *pistas.get(nombre, [])]):
                continue
            libre = Path(cwd) / ".free"
            libre.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(skill, libre / f"cli-{nombre}-SKILL.md")
            lineas.append(f"- {nombre}: `{exe.as_posix()}`. Instrucciones: `.free/cli-{nombre}-SKILL.md` en la carpeta de trabajo.")
        return CABECERA + "\n" + "\n".join(lineas) if lineas else ""
    except Exception:
        return ""


def con_nota(texto, cwd) -> str:
    nota = nota_cli(texto, cwd)
    return texto + "\n\n" + nota if nota else texto
