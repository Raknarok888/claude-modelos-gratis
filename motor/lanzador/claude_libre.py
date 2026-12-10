#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude-libre: Claude Code con modelos gratis que no son de Anthropic, para cuando se acaban los créditos.

  claude-libre [opciones de claude]   perfil ligero con los niveles gratis. Arranca el router si hace falta. Esta sesión
                                      va fijada en modo libre y no cambia el modo general del router.
  claude-libre --hibrido [opciones]   tu Claude de siempre, pero pasando por el router en modo Anthropic y con paso
                                      automático a modo libre si Anthropic dice que no quedan créditos.
  claude-libre --estado               dice si el router está vivo y qué modo tiene.
  claude-libre --detener              para el router (solo ese proceso, el que contesta en el puerto).
  claude-libre --panel                abre el panel web del router en el navegador.
  claude-libre --router               arranca solo el router (si no está vivo) y sale; no cambia su modo.

Todo lo demás (por ejemplo -p "texto", --resume, --model sonnet) se pasa tal cual a claude. Para una tarea larga o de
varias líneas, mejor por la entrada: Get-Content tarea.txt | claude-libre -p
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("MODELOS_LIBRES_HOME") or (Path.home() / ".modelos-libres"))
PUERTO = int(os.environ.get("MODELOS_LIBRES_PUERTO", 8795))
URL = f"http://127.0.0.1:{PUERTO}"
# Medido el 18-10-2026 con un servidor de prueba: esta lista da ~10.800 tokens por petición (el setup completo
# del usuario manda ~177.000 y un modelo gratis no lo admite). --bare solo deja 4 herramientas y no admite Agent.
HERRAMIENTAS = "Agent,Bash,Edit,Glob,Grep,PowerShell,Read,WebFetch,WebSearch,Write"
PROMPT = RAIZ / "lanzador" / "libre_prompt.md"
MCP_VACIO = RAIZ / "lanzador" / "mcp_vacio.json"
# Cerebro (reparto por dificultad) y panel de agentes ya existen; "modelos" es el panel de este proyecto.
MODS = [Path.home() / ".claude" / "mods" / n for n in ("cerebro", "panel-agentes", "modelos")]
# Variables del entorno que no deben llegar al claude de modo libre (un modelo gratis con Bash las podría leer).
SECRETO = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.I)
NOMBRES = {"dificil": "Difícil", "medio": "Medio", "rapido": "Fácil"}
AUTO = "libre/auto"  # el cerebro reparte por dificultad; el router lo sirve con el nivel medio si nadie lo reescribe
RECUERDO = "modelo_free.txt"  # el último modelo elegido en /model dentro de claude-libre
CATALOGO = Path(os.environ.get("MODELOS_LIBRES_CATALOGO") or (RAIZ / "catalogo.json"))


def llamar(ruta: str, cuerpo: dict | None = None, espera: float = 3.0):
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    req = urllib.request.Request(URL + ruta, data=datos, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return json.loads(r.read())
    except Exception:
        return None


def router_vivo() -> bool:
    """Vivo y de verdad el nuestro: otro programa que ocupe el puerto no debe recibir el token de la suscripción."""
    s = llamar("/_libre/salud")
    return bool(s) and s.get("app") == "modelos-libres"


def puerto_ocupado() -> bool:
    """Algo escucha en el puerto (sea o no el router)."""
    try:
        with socket.create_connection(("127.0.0.1", PUERTO), timeout=0.5):
            return True
    except OSError:
        return False


def arrancar(modo: str | None = None, auto: bool = False) -> bool:
    orden = [sys.executable, str(RAIZ / "router" / "router.py"), "--puerto", str(PUERTO)]
    if modo:
        orden += ["--modo", modo]
    if auto:
        orden.append("--auto")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(orden, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=flags, close_fds=True)
    for _ in range(60):
        if router_vivo():
            return True
        if proc.poll() is not None:  # el router salió (por ejemplo, el puerto ya estaba cogido): no queda nada vivo
            return False
        time.sleep(0.25)
    return False


def asegurar_router(modo: str | None = None, auto: bool = False) -> None:
    """Deja el router vivo. Si ya lo estaba no toca su modo: lo comparten todas las sesiones."""
    if router_vivo():
        return
    if puerto_ocupado():
        sys.exit(f"El puerto {PUERTO} lo usa otro programa que no es el router. Ciérralo, o elige otro puerto con "
                 f"la variable MODELOS_LIBRES_PUERTO.")
    if not arrancar(modo, auto):
        sys.exit("No pude arrancar el router en " + URL)


def buscar_claude() -> str | None:
    """El claude de verdad. El atajo claude.cmd de npm pasa los argumentos por cmd.exe, que corta las tareas con saltos
    de línea y expande %VARIABLES%; se salta y se usa claude.exe directamente cuando se puede."""
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"  # que which no mire la carpeta actual primero
    ruta = shutil.which("claude")
    if not ruta:
        return None
    if ruta.lower().endswith((".cmd", ".bat")):
        exe = Path(ruta).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if exe.exists():
            return str(exe)
    return ruta


def entorno_libre(base: dict) -> dict:
    """Entorno del claude de modo libre: sin claves ni tokens, salvo la credencial falsa que usa con el router.
    GIT_CEILING_DIRECTORIES impide que git suba hasta la carpeta personal (que es un repositorio): así el estado de
    ese repositorio (rama, usuario, nombres de archivos de memoria) no viaja a los modelos gratis."""
    env = {k: v for k, v in base.items() if not SECRETO.search(k)}
    env.update(ANTHROPIC_BASE_URL=URL, ANTHROPIC_AUTH_TOKEN="local", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               ANTHROPIC_CUSTOM_HEADERS="x-libre-sesion: libre", GIT_CEILING_DIRECTORIES=str(Path.home()),
               ANTHROPIC_DEFAULT_MODEL=AUTO)  # la fila «Default» de /model también es gratis
    return env


def filas_picker(cat: dict, estado: dict | None) -> list[dict]:
    """Filas de /model: «Automático» y cada modelo gratis que se puede usar. Nada de Anthropic, vetados ni sin clave.
    estado es /_libre/estado del router (None si no contestó: entonces solo manda el catálogo)."""
    info = {}
    for lista in ((estado or {}).get("niveles") or {}).values():
        for m in lista or []:
            info.setdefault(m.get("alias"), m)
    filas = [{"model": AUTO, "label": "Automático",
              "description": "el cerebro elige difícil, medio o fácil según la tarea; si uno falla pasa a otro"}]
    for alias, m in (cat.get("modelos") or {}).items():
        e = info.get(alias, {})
        if (alias in (cat.get("lista_negra") or {}) or m.get("proveedor") == "anthropic"
                or alias.lower().startswith("claude") or str(m.get("id", "")).lower().startswith("claude")
                or e.get("vetado") or e.get("clave") is False):
            continue
        texto = f"{m.get('proveedor', '?')} · {int(m.get('ctx') or 0) // 1000}k de contexto"
        if e.get("cuarentena_hasta"):
            texto += f" · en cuarentena hasta {e['cuarentena_hasta']} (falla mucho ahora)"
        filas.append({"model": "libre/" + alias, "label": alias, "description": texto})
    return filas


def orden_libre(claude: str, argv: list[str], filas: list[dict], modelo: str) -> list[str]:
    """Orden del claude de modo libre. --settings lleva el lineup de /model, que sustituye al de Anthropic."""
    orden = [claude, "--strict-mcp-config", "--mcp-config", str(MCP_VACIO), "--setting-sources", ""]
    if "--settings" not in argv:
        orden += ["--settings", json.dumps({"modelPicker": {"replaceBuiltInOptions": True, "options": filas}},
                                           ensure_ascii=False)]
    if "--tools" not in argv:
        orden += ["--tools", HERRAMIENTAS]
    if PROMPT.exists():
        orden += ["--append-system-prompt-file", str(PROMPT)]
    if "--model" not in argv:
        orden += ["--model", modelo]
    for mod in MODS:
        if mod.exists():
            orden += ["--plugin-dir", str(mod)]
    return orden + list(argv)


def modelo_inicial(casa: Path, filas: list[dict]) -> str:
    """El último modelo elegido en /model dentro de claude-libre, si sigue en la lista; si no, Automático."""
    try:
        guardado = (casa / RECUERDO).read_text(encoding="utf-8").strip()
    except OSError:
        return AUTO
    return guardado if guardado in {f["model"] for f in filas} else AUTO


def ruta_ajustes_usuario() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")) / "settings.json"


class Guardian:
    """/model guarda la elección en ~/.claude/settings.json, el mismo archivo del Claude normal: un «libre/...» ahí
    rompería las sesiones normales (Anthropic no conoce ese modelo). El guardián devuelve la clave «model» a su valor
    bueno y guarda la elección aparte, solo para claude-libre. Medido el 02-11 con /model en una ConPTY: Claude Code
    escribe «"model": "libre/qwen35-397b-ovh"» en ese archivo.
    Límite conocido: si una sesión normal elige «Default» mientras claude-libre está abierto, el guardián lo deshace."""

    def __init__(self, ruta: Path, casa: Path):
        self.ruta, self.casa = ruta, casa
        d = self._leer()
        actual = (d or {}).get("model")
        # Un libre/ al arrancar es resto de un cierre a lo bruto: el valor bueno es «sin modelo».
        self.bueno = None if not isinstance(actual, str) or actual.startswith("libre/") else actual

    def _leer(self) -> dict | None:
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) else None

    def revisar(self) -> None:
        d = self._leer()
        if d is None:
            return
        actual = d.get("model")
        if isinstance(actual, str) and actual.startswith("libre/"):
            self._recordar(actual)
        elif actual is None and self.bueno is not None:
            self._recordar(None)  # se eligió «Default» en claude-libre
        else:
            self.bueno = actual  # cambio del Claude normal: se respeta
            return
        if self.bueno is None:
            d.pop("model", None)
        else:
            d["model"] = self.bueno
        try:
            self.ruta.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _recordar(self, modelo: str | None) -> None:
        try:
            if modelo is None:
                (self.casa / RECUERDO).unlink(missing_ok=True)
            else:
                self.casa.mkdir(parents=True, exist_ok=True)
                (self.casa / RECUERDO).write_text(modelo, encoding="utf-8")
        except OSError:
            pass


def ejecutar_vigilado(orden: list[str], env: dict, guardian: Guardian) -> int:
    """Como subprocess.call, revisando los ajustes del usuario cada medio segundo y al salir."""
    parar = threading.Event()

    def vigilar():
        while not parar.wait(0.5):
            guardian.revisar()

    hilo = threading.Thread(target=vigilar, daemon=True)
    hilo.start()
    try:
        with subprocess.Popen(orden, env=env) as p:
            try:
                return p.wait()
            except BaseException:
                p.kill()
                raise
    finally:
        parar.set()
        hilo.join(timeout=2)
        guardian.revisar()


def estado() -> int:
    # Primero, que sea nuestro router: otro programa en el puerto puede contestar cualquier cosa.
    if not router_vivo():
        if puerto_ocupado():
            print(f"El puerto {PUERTO} lo usa otro programa, no el router.")
        else:
            print(f"Router parado ({URL}). Arranca con: claude-libre --router")
        return 1
    s = llamar("/_libre/estado")
    if not isinstance(s, dict) or "niveles" not in s:
        print(f"El router de {URL} contestó algo que no entiendo; prueba claude-libre --detener y vuelve a arrancarlo.")
        return 1
    print(f"Router vivo en {URL} · modo general {s['modo']} · paso automático {'sí' if s['auto_libre'] else 'no'} · pid {s['pid']}")
    if s.get("nota"):
        print("Nota:", s["nota"])
    for nivel, filas in s["niveles"].items():
        listos = [f["alias"] for f in filas if not f["enfriado"] and f["clave"]]
        print(f"  {NOMBRES.get(nivel, nivel)}: {len(listos)} de {len(filas)} listos · primero: {listos[0] if listos else '—'}")
    return 0


def detener() -> int:
    if not router_vivo():
        if puerto_ocupado():
            print(f"El puerto {PUERTO} lo usa otro programa, no el router: no lo toco.")
            return 1
        print("El router ya estaba parado.")
        return 0
    # El PID lo da el propio router que contesta, nunca un fichero que pudo quedar viejo: así no se mata otro proceso.
    s = llamar("/_libre/estado") or {}
    pid = int(s.get("pid", 0) or 0)
    if not pid:
        print("No sé el PID del router; ciérralo a mano.")
        return 1
    try:
        os.kill(pid, 15)
    except Exception as e:
        print("No pude pararlo:", e)
        return 1
    for _ in range(20):
        if llamar("/_libre/salud") is None:
            print("Router parado.")
            return 0
        time.sleep(0.25)
    print("El router sigue vivo.")
    return 1


def main(argv: list[str]) -> int:
    if not sys.stdout.isatty():
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if argv[:1] == ["--argv-en-entorno"]:
        # El atajo de PowerShell manda los argumentos en JSON por el entorno: PowerShell 5.1 rompe las comillas dobles.
        try:
            leido = json.loads(os.environ.pop("CLAUDE_LIBRE_ARGV", "[]") or "[]")
        except Exception:
            sys.exit("No entendí los argumentos que mandó el atajo de PowerShell.")
        argv = [leido] if isinstance(leido, str) else [str(a) for a in (leido or [])]
    if argv[:1] == ["--eco-argv"]:  # solo para pruebas: enseña los argumentos tal como llegan, sin lanzar nada
        print(json.dumps(argv[1:]))
        return 0
    if argv[:1] in (["--estado"], ["estado"]):
        return estado()
    if argv[:1] in (["--detener"], ["detener"]):
        return detener()
    if argv[:1] == ["--router"]:
        asegurar_router()
        print("Router vivo en " + URL)
        return 0
    if argv[:1] == ["--panel"]:
        asegurar_router()
        webbrowser.open(URL + "/_libre/")
        return 0
    if argv[:1] in (["--ayuda"], ["--help"], ["-h"]):
        print(__doc__)
        return 0

    claude = buscar_claude()
    if not claude:
        sys.exit("No encuentro claude en el PATH.")

    if argv[:1] == ["--hibrido"]:
        # Tu sesión de siempre: usa el modo general del router. Solo se asegura de que el paso automático esté puesto.
        asegurar_router("anthropic", True)
        llamar("/_libre/auto", {"auto": True})
        env = dict(os.environ, ANTHROPIC_BASE_URL=URL)
        env.pop("ANTHROPIC_API_KEY", None)
        env.pop("ANTHROPIC_AUTH_TOKEN", None)
        orden = [claude] + argv[1:]
    else:
        # Sesión de modo libre: va fijada en libre con una cabecera, así que no toca el modo general del router.
        asegurar_router()
        env = entorno_libre(os.environ)
        # Sin --disable-slash-commands: además de las skills apaga los comandos de los mods y los propios, y dentro de
        # claude-libre salía «Unknown command: /modelos» (revisor final, 18-10). Las skills no se pueden usar igual:
        # la herramienta Skill no está en la lista de herramientas.
        try:
            cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cat = {}
        filas = filas_picker(cat, llamar("/_libre/estado"))
        orden = orden_libre(claude, argv, filas, modelo_inicial(HOME, filas))
        return ejecutar_vigilado(orden, env, Guardian(ruta_ajustes_usuario(), HOME))
    return subprocess.call(orden, env=env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
