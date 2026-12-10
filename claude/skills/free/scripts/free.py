#!/usr/bin/env python3
"""Informe de uso de modelos libres y niveles del router."""

import json
import sys
import urllib.request
from datetime import datetime, timedelta
from collections import defaultdict

RUTA_PETICIONES = r"__HOME__\.modelos-libres\peticiones.jsonl"
URL_ESTADO = "http://127.0.0.1:8795/_libre/estado"


def parsear_hora(desde_str, ahora=None):
    """Devuelve datetime desde 'AAAA-MM-DD HH:MM' o HH:MM, la última vez que fue esa hora.

    Pasada la medianoche, «22:40» es la de ayer: con la de hoy quedaría en el futuro y el informe saldría vacío.
    """
    ahora = ahora or datetime.now()
    if " " in desde_str:
        return datetime.strptime(desde_str, "%Y-%m-%d %H:%M")
    desde = datetime.strptime(f"{ahora.date()} {desde_str}", "%Y-%m-%d %H:%M")
    return desde - timedelta(days=1) if desde > ahora else desde


def comando_informe(desde_str):
    """Lee peticiones.jsonl e imprime informe clasificado."""
    try:
        desde = parsear_hora(desde_str) if desde_str else None
    except ValueError:
        print(f"Formato de fecha no válido: {desde_str}")
        print("Usa --desde HH:MM o --desde 'AAAA-MM-DD HH:MM'")
        sys.exit(1)

    gratis = 0
    claude_agente = 0
    ayudas = 0
    hilo = 0
    total = 0

    stats_destino = defaultdict(lambda: {"peticiones": 0, "ms_total": 0, "tokens_in": 0})
    stats_hilo = defaultdict(lambda: {"peticiones": 0})

    try:
        with open(RUTA_PETICIONES, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    p = json.loads(linea)
                except json.JSONDecodeError:
                    continue

                t_str = p.get("t")
                if desde and t_str:
                    try:
                        t_pet = datetime.strptime(t_str, "%Y-%m-%d %H:%M:%S")
                        if t_pet < desde:
                            continue
                    except ValueError:
                        pass

                modo = p.get("modo", "")
                destino = p.get("destino")
                pedido = p.get("pedido", "")
                status = p.get("status")
                ms = p.get("ms", 0)
                bytes_resp = p.get("bytes", 0)
                tokens_in = p.get("tokens_in", 0)

                if status == "fallo" or destino is None:
                    continue

                total += 1

                es_gratis = destino != "anthropic"
                es_claude = destino == "anthropic"

                if es_gratis:
                    gratis += 1
                    stats_destino[destino]["peticiones"] += 1
                    stats_destino[destino]["ms_total"] += ms
                    stats_destino[destino]["tokens_in"] += tokens_in
                elif es_claude:
                    pedido_lower = pedido.lower()
                    if "opus" in pedido_lower or "fable" in pedido_lower:
                        hilo += 1
                        modelo = "opus" if "opus" in pedido_lower else "fable"
                        stats_hilo[modelo]["peticiones"] += 1
                    elif "sonnet" in pedido_lower or "haiku" in pedido_lower:
                        if bytes_resp > 20000:
                            claude_agente += 1
                            stats_destino[destino]["peticiones"] += 1
                            stats_destino[destino]["ms_total"] += ms
                            stats_destino[destino]["tokens_in"] += tokens_in
                        else:
                            ayudas += 1

    except FileNotFoundError:
        print(f"No se encontró el archivo: {RUTA_PETICIONES}")
        sys.exit(1)

    m = gratis + claude_agente
    pct = (gratis / m * 100) if m > 0 else 0
    print(f"Agentes: gratis {gratis} de {m} ({pct:.0f} %)")
    print()

    print("Destino           Peticiones   ms media   tokens_in")
    print("-" * 50)
    for dest in sorted(stats_destino.keys()):
        s = stats_destino[dest]
        ms_media = s["ms_total"] / s["peticiones"] if s["peticiones"] > 0 else 0
        print(f"{dest:<18} {s['peticiones']:>10}   {ms_media:>8.1f}   {s['tokens_in']:>9}")
    print()

    if hilo > 0:
        print("Hilo (opus/fable):")
        for modelo in sorted(stats_hilo.keys()):
            s = stats_hilo[modelo]
            print(f"  {modelo}: {s['peticiones']} peticiones")
        print()

    print(f"Archivo leído: {RUTA_PETICIONES}")


def comando_niveles():
    """Consulta el estado del router e imprime los 3 primeros alias por nivel."""
    try:
        req = urllib.request.Request(URL_ESTADO)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        print("No se pudo conectar con el router en", URL_ESTADO)
        sys.exit(2)

    niveles = data.get("niveles", {})
    if not niveles:
        print("No hay niveles en la respuesta del router.")
        sys.exit(0)

    print("Primeros 3 alias por nivel (clave=true, enfriado=false):")
    print()

    for nombre, alias_list in niveles.items():
        primeros = []
        for a in alias_list:
            if a.get("clave") is True and a.get("enfriado") is False:
                primeros.append(a.get("alias", ""))
                if len(primeros) >= 3:
                    break
        if primeros:
            print(f"{nombre}: {', '.join(primeros)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("Uso: free.py informe [--desde HH:MM | --desde 'AAAA-MM-DD HH:MM']")
        print("     free.py niveles")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "informe":
        desde = None
        i = 2
        while i < len(sys.argv):
            if sys.argv[i] == "--desde" and i + 1 < len(sys.argv):
                desde = sys.argv[i + 1]
                i += 2
            else:
                i += 1
        comando_informe(desde)
    elif cmd == "niveles":
        comando_niveles()
    else:
        print(f"Comando no reconocido: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()