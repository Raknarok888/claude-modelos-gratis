"""Instala el sistema de modelos gratis para Claude Code (Windows).

Qué hace:
  1. Copia motor/ (router, drivers de opencode y freebuff, lanzador) a --motor (por defecto ~/modelos-libres).
  2. Copia mods, skills, agentes y el workflow a tu carpeta de Claude Code (por defecto ~/.claude).
  3. Rellena las rutas (__HOME__, __MOTOR__, ...) con las tuyas.
  4. Crea ~/.modelos-libres/claves.json vacío si no existe (tú pones tus claves; ver docs/CLAVES.md).
  5. Añade los mods a CLAUDE_CODE_PLUGIN_DIRS en ~/.claude/settings.json (con copia de seguridad antes).
  6. Deja los atajos claude-libre / claude-libre.cmd en la carpeta global de npm.

Uso:
  python instalar.py                 # instala; no pisa nada que ya exista
  python instalar.py --forzar        # pisa lo que ya exista (hace copia .antes-instalar antes)
  python instalar.py --en-seco       # solo dice qué haría
  python instalar.py --sin-settings  # no toca settings.json (te dice qué añadir a mano)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MODS = ["modelos", "opencode", "freebuff"]
TEXTO = {".py", ".ts", ".tsx", ".js", ".json", ".md", ".txt", ".html", ".ps1", ".cmd", ".toml", ""}


def marcadores(home: Path, motor: Path) -> dict[str, str]:
    h = home.as_posix()                       # C:/Users/ana
    unidad, resto = h.split(":", 1) if ":" in h else ("c", h)
    return {
        "__MOTOR__": motor.as_posix(),
        "__HOME_JS_LOWER__": str(home).lower().replace("\\", "\\\\"),
        "__HOME_GITBASH__": f"/{unidad.lower()}{resto}",
        "__HOME__": h,
        "__USUARIO__": home.name,
    }


def rellenar(texto: str, m: dict[str, str]) -> str:
    for k, v in m.items():
        texto = texto.replace(k, v)
    return texto


def copiar_arbol(org: Path, dst: Path, m: dict[str, str], forzar: bool, seco: bool, log: list[str]) -> None:
    if dst.exists() and not forzar:
        log.append(f"YA EXISTE (no lo toco; usa --forzar): {dst}")
        return
    if dst.exists():
        copia = dst.with_name(dst.name + f".antes-instalar-{time.strftime('%Y%m%d-%H%M%S')}")
        log.append(f"copia de seguridad: {copia}")
        if not seco:
            shutil.move(str(dst), str(copia))
    log.append(f"instalo: {dst}")
    if seco:
        return
    archivos = [org] if org.is_file() else [p for p in org.rglob("*") if p.is_file()]
    for f in archivos:
        destino = dst if org.is_file() else dst / f.relative_to(org)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() in TEXTO:
            try:
                destino.write_text(rellenar(f.read_text(encoding="utf-8"), m), encoding="utf-8", newline="")
                continue
            except UnicodeDecodeError:
                pass
        shutil.copy2(f, destino)


def poner_plugin_dirs(settings: Path, dirs: list[Path], seco: bool, log: list[str]) -> None:
    datos = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    env = datos.setdefault("env", {})
    actuales = [d for d in env.get("CLAUDE_CODE_PLUGIN_DIRS", "").split(";") if d]
    nuevos = [str(d) for d in dirs if str(d) not in actuales]
    if not nuevos:
        log.append("settings.json ya tenía los mods en CLAUDE_CODE_PLUGIN_DIRS")
        return
    env["CLAUDE_CODE_PLUGIN_DIRS"] = ";".join(actuales + nuevos)
    log.append(f"settings.json: añado {len(nuevos)} mods a CLAUDE_CODE_PLUGIN_DIRS")
    if seco:
        return
    if settings.exists():
        shutil.copy2(settings, settings.with_name(f"settings.json.antes-modelos-gratis-{time.strftime('%Y%m%d-%H%M%S')}"))
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def carpeta_npm() -> Path | None:
    npm = shutil.which("npm")
    if not npm:
        return None
    try:
        r = subprocess.run([npm, "prefix", "-g"], capture_output=True, text=True, timeout=60)
        return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--motor", type=Path, help="dónde va el motor (por defecto <home>/modelos-libres)")
    ap.add_argument("--claude", type=Path, help="carpeta de Claude Code (por defecto <home>/.claude)")
    ap.add_argument("--forzar", action="store_true")
    ap.add_argument("--en-seco", action="store_true")
    ap.add_argument("--sin-settings", action="store_true")
    ap.add_argument("--sin-atajos", action="store_true", help="no crea claude-libre en la carpeta de npm")
    a = ap.parse_args()

    home = a.home.resolve()
    motor = (a.motor or home / "modelos-libres").resolve()
    claude = (a.claude or home / ".claude").resolve()
    m = marcadores(home, motor)
    log: list[str] = []
    seco = a.en_seco

    copiar_arbol(AQUI / "motor", motor, m, a.forzar, seco, log)

    mods = MODS
    for nombre in mods:
        copiar_arbol(AQUI / "claude/mods" / nombre, claude / "mods" / nombre, m, a.forzar, seco, log)
    for skill in ("free", "freegrupo"):
        copiar_arbol(AQUI / "claude/skills" / skill, claude / "skills" / skill, m, a.forzar, seco, log)
    for ag in ("opencode.md", "freebuff.md"):
        copiar_arbol(AQUI / "claude/agents" / ag, claude / "agents" / ag, m, a.forzar, seco, log)
    copiar_arbol(AQUI / "claude/workflows/motores-gratis.js", claude / "workflows/motores-gratis.js", m, a.forzar,
                 seco, log)

    # claves: solo la plantilla vacía, nunca valores
    datos = home / ".modelos-libres"
    claves = datos / "claves.json"
    if claves.exists():
        log.append(f"claves ya existe, no la toco: {claves}")
    else:
        log.append(f"creo plantilla de claves vacía: {claves}")
        if not seco:
            datos.mkdir(parents=True, exist_ok=True)
            shutil.copy2(AQUI / "claves.example.json", claves)

    dirs = [claude / "mods" / n for n in mods]
    if a.sin_settings:
        log.append("NO toco settings.json. Añade a mano en env.CLAUDE_CODE_PLUGIN_DIRS (separado por ;):")
        log.extend(f"    {d}" for d in dirs)
    else:
        poner_plugin_dirs(claude / "settings.json", dirs, seco, log)

    if not a.sin_atajos:
        npm = carpeta_npm()
        if npm is None:
            log.append("no encontré npm: el atajo claude-libre no se crea (usa python <motor>/lanzador/claude_libre.py)")
        else:
            for f in ("claude-libre.cmd", "claude-libre"):
                destino = npm / f
                if destino.exists() and not a.forzar:
                    log.append(f"YA EXISTE (no lo toco): {destino}")
                    continue
                log.append(f"atajo: {destino}")
                if not seco:
                    destino.write_text(rellenar((AQUI / "motor/lanzador" / f).read_text(encoding="utf-8"), m),
                                       encoding="utf-8", newline="")

    faltan = [c for c in ("opencode", "freebuff", "claude") if not shutil.which(c)]
    print("\n".join(log))
    print()
    if faltan:
        print("Faltan en el PATH: " + ", ".join(faltan) + "  (ver docs/OPENCODE-FREEBUFF.md)")
    print("Siguiente: pon tus claves en " + str(claves) + " (docs/CLAVES.md) y reinicia Claude Code.")
    print("Luego, dentro de Claude Code: /modelos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
