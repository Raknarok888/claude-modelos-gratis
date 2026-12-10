#!/usr/bin/env python3
"""consola/nota_cli.py con un hub falso (CLI_HUB_RAIZ): nombre, alias, sin coincidencia, ya mencionado, hub inexistente,
pistas mal formadas, SKILL.md copiado, tope de 3 y con_nota. Imprime COMPROBADOS n; falla con assert."""
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "consola"))
n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


hub = Path(tempfile.mkdtemp(prefix="check_nota_")) / "hub"
cwd = Path(tempfile.mkdtemp(prefix="check_nota_cwd_"))


def harness(nombre, con_skill=True, con_exe=True):
    if con_exe:
        exe = hub / ".venv" / "Scripts" / f"cli-anything-{nombre}.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("", encoding="utf-8")
    if con_skill:
        sk = hub / ".venv" / "Lib" / "site-packages" / "cli_anything" / nombre.replace("-", "_") / "skills" / "SKILL.md"
        sk.parent.mkdir(parents=True, exist_ok=True)
        sk.write_text(f"# skill de {nombre}\n", encoding="utf-8")


os.environ["CLI_HUB_RAIZ"] = str(hub)
import nota_cli  # noqa: E402

ok(nota_cli.nota_cli("haz un diagrama mermaid", str(cwd)) == "", "hub inexistente -> ''")
ok(nota_cli.con_nota("hola", str(cwd)) == "hola", "con_nota sin hub no cambia el texto")

harness("mermaid")
harness("drawio")
harness("sin-skill", con_skill=False)
harness("two-words")
nota = nota_cli.nota_cli("Dibuja un MERMAID del flujo", str(cwd))
exe = (hub / ".venv" / "Scripts" / "cli-anything-mermaid.exe").as_posix()
esperada = ("Herramienta ya instalada para esta tarea (úsala en vez de instalar otra cosa):\n"
            f"- mermaid: `{exe}`. Instrucciones: `.free/cli-mermaid-SKILL.md` en la carpeta de trabajo.")
ok(nota == esperada, f"formato exacto por nombre: {nota!r}")
copia = cwd / ".free" / "cli-mermaid-SKILL.md"
ok(copia.read_text(encoding="utf-8") == "# skill de mermaid\n", "SKILL.md copiado")
ok(nota_cli.nota_cli("mermaidx no es palabra completa", str(cwd)) == "", "palabra completa")
ok(nota_cli.nota_cli("quiero algo sin relacion", str(cwd)) == "", "sin coincidencia -> ''")
ok(nota_cli.nota_cli("usa sin-skill", str(cwd)) == "", "sin SKILL.md no es harness")
ok("two-words" in nota_cli.nota_cli("usa two-words", str(cwd)), "nombre con guion")
ok((cwd / ".free" / "cli-two-words-SKILL.md").exists(), "copia de nombre con guion")

ok(nota_cli.nota_cli("haz un mermaid con cli-anything-mermaid", str(cwd)) == "", "ya mencionado -> ''")
ok(nota_cli.con_nota("haz un mermaid con cli-anything-mermaid", str(cwd)) == "haz un mermaid con cli-anything-mermaid",
   "con_nota ya mencionado no cambia")
t = nota_cli.nota_cli("mermaid y drawio", str(cwd))
ok("- drawio:" in t and "- mermaid:" not in nota_cli.nota_cli("mermaid y drawio con cli-anything-mermaid", str(cwd)),
   "solo el mencionado se omite")

# alias
(hub / "pistas.json").write_text('{"mermaid": ["diagrama de flujo", "flowchart"]}', encoding="utf-8")
ok("- mermaid:" in nota_cli.nota_cli("Hazme un Diagrama de Flujo", str(cwd)), "alias")
ok("- mermaid:" in nota_cli.nota_cli("a flowchart please", str(cwd)), "alias 2")
# pistas mal formadas
for malo in ("{no es json", "[1,2]", '{"mermaid": 5}', '{"mermaid": [1, null]}', ""):
    (hub / "pistas.json").write_text(malo, encoding="utf-8")
    ok(nota_cli.nota_cli("diagrama de flujo", str(cwd)) == "", f"pistas mal formadas {malo!r} ignoradas")
    ok("- mermaid:" in nota_cli.nota_cli("un mermaid", str(cwd)), f"y el nombre sigue valiendo {malo!r}")

# tope de 3
for nm in ("aa", "bb", "cc", "dd"):
    harness(nm)
t = nota_cli.nota_cli("aa bb cc dd", str(cwd))
ok(t.count("\n- ") == 3, f"como mucho 3: {t}")

ok(nota_cli.nota_cli("mermaid", None) == "", "cwd inválido no lanza")
ok(nota_cli.nota_cli(None, str(cwd)) == "", "texto inválido no lanza")
tx = "dibuja un mermaid"
ok(nota_cli.con_nota(tx, str(cwd)) == tx + "\n\n" + nota_cli.nota_cli(tx, str(cwd)), "con_nota = texto + 2 saltos + nota")

print(f"COMPROBADOS {n}")
