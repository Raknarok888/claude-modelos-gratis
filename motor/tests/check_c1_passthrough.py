#!/usr/bin/env python3
"""C1: en modo anthropic el router reenvía sin tocar nada. claude -p vía router responde con el modelo
real de Anthropic usando el OAuth del usuario. Gasta una petición mínima de Haiku.
Imprime COMPROBADOS n; falla con assert."""
import os
import shutil
import subprocess
import tempfile

import util


def main() -> None:
    n = 0
    claude = shutil.which("claude")
    assert claude, "no encuentro claude en el PATH"
    trabajo = tempfile.mkdtemp(prefix="ml_c1_")
    try:
        with util.router(modo="anthropic") as r:
            env = dict(r.env, ANTHROPIC_BASE_URL=r.url)
            env.pop("ANTHROPIC_API_KEY", None)
            env.pop("ANTHROPIC_AUTH_TOKEN", None)
            res = subprocess.run(
                [claude, "-p", "Responde solo con la palabra OK.", "--model", "haiku", "--setting-sources", "project",
                 "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands",
                 "--no-session-persistence", "--max-turns", "1"],
                cwd=trabajo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
            salida = (res.stdout or "") + (res.stderr or "")
            assert "OK" in (res.stdout or ""), f"sin OK en la salida: {salida[-500:]!r}"
            n += 1
            log = r.log()
            reales = [e for e in log if e.get("destino") == "anthropic"]
            assert reales, f"nada pasó por el router: {log}"
            assert all(e["status"] == 200 for e in reales), reales
            n += 1
            assert not [e for e in log if e.get("destino") not in ("anthropic",)], "salió tráfico a un modelo libre"
            n += 1
            assert any((e.get("tokens_out") or 0) > 0 for e in reales), reales
            n += 1
            print("peticiones reenviadas:", [(e["pedido"], e["status"], e["tokens_in"], e["tokens_out"]) for e in reales])
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()
