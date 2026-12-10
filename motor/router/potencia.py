# Tabla de «potencia» por modelo y nivel de dificultad.
# Lee las tablas Markdown de listas/*.md y escribe listas/potencia.json.
# Uso: python router/potencia.py [--salida RUTA]
import json
import re
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LISTAS = RAIZ / "listas"
SALIDA_POR_DEFECTO = LISTAS / "potencia.json"

# Categorías que se leen (id de categoría → fichero de lista)
LISTAS_CATEGORIAS = {
    "codigo-agentes": "codigo-agentes.md",
    "razonamiento": "razonamiento.md",
    "conocimiento-general": "conocimiento-general.md",
    "contexto-largo": "contexto-largo.md",
    "velocidad": "velocidad.md",
    "herramientas": "herramientas.md",
}

# Nombre exacto de la fila en la lista (columna «Modelo») → ids del catálogo.
# Un nombre puede mapear a varios ids (distintas vías del mismo modelo).
MAPA = {
    "GLM-5.3 (Z.ai)": ["glm53-nvidia", "oc:nvidia-glm-5.3"],
    "GLM-5.3-Flash (Z.ai)": ["fb:glm-5.3-flash", "oc:glm-5.3-flash-free"],
    "DeepSeek V4.1 Flash (DeepSeek)": ["fb:deepseek-v4.1-flash", "oc:deepseek-v4.1-flash-free", "deepseek-v41-flash-nvidia", "oc:nvidia-deepseek-v4.1-flash"],
    "DeepSeek V4.1 Flash (sin razonar) (DeepSeek)": ["fb:deepseek-v4.1-flash", "oc:deepseek-v4.1-flash-free", "deepseek-v41-flash-nvidia", "oc:nvidia-deepseek-v4.1-flash"],
    "Beam 1.0 (Reflection AI)": ["beam-ollama", "oc:beam-free"],
    "Beam 1.0 (Reflection)": ["beam-ollama", "oc:beam-free"],
    "Nemotron 3 Ultra 550B (NVIDIA)": ["nemotron-ultra-nvidia", "nemotron-ultra", "nemotron-ultra-ollama",
                                       "oc:openrouter-nemotron-3-ultra-550b-a55b-free", "oc:nemotron-3-ultra-free",
                                       "oc:nvidia-nemotron-3-ultra-550b-a55b"],
    "Nemotron 3.5 Super VL (NVIDIA)": ["nemotron-super-vl", "oc:nemotron-3.5-super-vl-free"],
    "Gemma 4 31B (Google)": ["gemma-31b", "gemma4-31b-ollama", "oc:openrouter-gemma-4-31b-it-free", "oc:ollama-cloud-gemma4-31b"],
    "gpt-oss 120B (OpenAI)": ["gpt-oss-120b-ollama", "oc:ollama-cloud-gpt-oss-120b"],
    "Inkling (Thinking Machines)": ["inkling"],
    "Inkling (Xhigh) (Thinking Machines)": ["inkling"],
    "Inkling Small (Thinking Machines)": ["inkling-small"],
    "Gemini 3.8 Flash (Google)": ["gemini38-flash"],
    "Gemini 3.5 Flash-Lite (Google)": ["gemini35-flash-lite", "oc:google-gemini-3.5-flash-lite"],
}

# Modelos de freebuff: id, nombre exacto del selector y multiplicador.
# Sus notas salen de las mismas listas vía MAPA (GLM-5.3-Flash, DeepSeek V4.1 Flash);
# MiMo v2.6 Flash, Glyph Cluster y Solar Pro 4 no están en las tablas de las 6 listas → null.
FREEBUFF = [
    {"id": "fb:glm-5.3-flash", "nombre": "GLM 5.3 Flash", "multiplicador": 4},
    {"id": "fb:deepseek-v4.1-flash", "nombre": "DeepSeek V4.1 Flash", "multiplicador": 3},
    {"id": "fb:glyph-cluster", "nombre": "Glyph Cluster", "multiplicador": 0},
    {"id": "fb:mimo-v2.6-flash-fast", "nombre": "MiMo v2.6 Flash Fast", "multiplicador": 2},
    {"id": "fb:solar-pro-4", "nombre": "Solar Pro 4", "multiplicador": 0},
    {"id": "fb:nemotron-3.5-lightning", "nombre": "Nemotron 3.5 Lightning", "multiplicador": 0},
    {"id": "fb:mimo-v2.6-flash-slow", "nombre": "MiMo v2.6 Flash Slow", "multiplicador": 1},
]
orden_fb = {fb["id"]: i for i, fb in enumerate(FREEBUFF)}

# Modelos de opencode (contrato opencode/CONTRATO.md): id «oc:<slug>» y nombre exacto que se le pasa a `opencode -m`.
# Slug = nombre sin «opencode/», con «/» y «:» cambiados por «-». Solo modelos de 0 $. En el orden del contrato;
# sus notas salen de las mismas listas vía MAPA; los que no están en las tablas (big-pickle, MiMo, Flint...) → null.
OPENCODE = [
    # 26-10: quitados los que no sirven (cuota de OpenCode Zen, OpenRouter sin clave, Ollama mensual, DeepSeek por NVIDIA);
    # motivo y fila de cada uno en listas/retirados-2026-10-26.json
    # por las claves gratis del router (NVIDIA NIM, Google AI Studio), que opencode usa si oc.py se las pasa
    {"id": "oc:nvidia-glm-5.3", "nombre": "nvidia/z-ai/glm-5.3"},
    {"id": "oc:nvidia-nemotron-3-ultra-550b-a55b", "nombre": "nvidia/nvidia/nemotron-3-ultra-550b-a55b"},
    {"id": "oc:google-gemini-3.5-flash-lite", "nombre": "google/gemini-3.5-flash-lite"},
]
orden_oc = {oc["id"]: i for i, oc in enumerate(OPENCODE)}

# Nivel → categoría de la nota
NIVEL_CATEGORIA = {
    "codigo": "codigo-agentes",
    "razonar": "razonamiento",
    "dificil": "razonamiento",
    "investigar": "contexto-largo",
    "medio": "conocimiento-general",
    "rapido": "velocidad",
}

FILA = re.compile(r"^\s*\|(.+)\|\s*$")
NUM = re.compile(r"\d+(?:[.,]\d+)?")


def parsear_tabla(texto):
    """Devuelve {nombre_fila: nota} de la primera tabla cuyo encabezado tiene columna de nota."""
    lineas = texto.splitlines()
    for i, linea in enumerate(lineas):
        if "|" not in linea or not FILA.match(linea):
            continue
        cabecera = [c.strip() for c in fila_celdas(linea)]
        idx_modelo = _indice_columna(cabecera, ("Modelo",))
        idx_nota = _indice_columna(cabecera, ("Nota", "Puntuación"))
        if idx_modelo is None or idx_nota is None:
            continue
        notas = {}
        # Saltar la línea separadora (|---|---|) y recorrer las filas de la tabla
        for l2 in lineas[i + 1:]:
            m = FILA.match(l2)
            if not m or re.fullmatch(r"[\s:|\-]+", m.group(1)):
                if not m:
                    break
                continue
            celdas = [c.strip() for c in fila_celdas(l2)]
            if len(celdas) <= max(idx_modelo, idx_nota):
                continue
            nombre = celdas[idx_modelo]
            n = NUM.search(celdas[idx_nota])
            notas[nombre] = float(n.group(0).replace(",", ".")) if n else None
        return notas
    return {}


def fila_celdas(linea):
    return linea.strip().strip("|").split("|")


def _indice_columna(cabecera, nombres):
    for nombre in nombres:
        if nombre in cabecera:
            return cabecera.index(nombre)
    return None


def leer_notas():
    """{categoría: {nombre_fila: nota o None}} usando la primera tabla válida de cada fichero."""
    notas = {}
    for cat, fichero in LISTAS_CATEGORIAS.items():
        notas[cat] = parsear_tabla((LISTAS / fichero).read_text(encoding="utf-8"))
    return notas


def construir():
    notas_listas = leer_notas()
    catalogo = json.loads((RAIZ / "catalogo.json").read_text(encoding="utf-8"))
    categorias = json.loads((LISTAS / "categorias.json").read_text(encoding="utf-8"))

    # {id_modelo: nota} por categoría, a partir del MAPA
    notas_modelo = {cat: {} for cat in LISTAS_CATEGORIAS}
    nombres = {}  # id → nombre en la lista
    for cat, filas in notas_listas.items():
        for nombre, nota in filas.items():
            for mid in MAPA.get(nombre, []):
                notas_modelo[cat].setdefault(mid, nota if nota is not None else None)
                nombres.setdefault(mid, nombre)

    # modelors: todos los ids de catalogo.json → modelos, más los de freebuff
    modelos = {}
    for mid, info in catalogo["modelos"].items():
        modelos[mid] = {
            "proveedor": info.get("proveedor"),
            "nombre_lista": nombres.get(mid),
            "notas": {cat: notas_modelo[cat].get(mid) for cat in LISTAS_CATEGORIAS},
        }
    for fb in FREEBUFF:
        mid = fb["id"]
        e = {
            "proveedor": "freebuff",
            "nombre_lista": nombres.get(mid),
            "notas": {cat: notas_modelo[cat].get(mid) for cat in LISTAS_CATEGORIAS},
            "nombre_freebuff": fb["nombre"],
            "multiplicador": fb["multiplicador"],
        }
        modelos[mid] = e
    for oc in OPENCODE:
        mid = oc["id"]
        modelos[mid] = {
            "proveedor": "opencode",
            "nombre_lista": nombres.get(mid),
            "notas": {cat: notas_modelo[cat].get(mid) for cat in LISTAS_CATEGORIAS},
            "nombre_opencode": oc["nombre"],
        }

    # niveles: cada nivel del catálogo, ordenado de mayor a menor nota en su categoría;
    # los null al final en el orden de catalogo.json → niveles (los fb:* y oc:* intercalados por su nota; a igual nota,
    # catálogo, freebuff y opencode, en ese orden).
    niveles_out = {}
    for nivel, ids_cat in catalogo["niveles"].items():
        cat = NIVEL_CATEGORIA[nivel]
        cat_reserva = "conocimiento-general"

        def valor(mid):
            n = modelos[mid]["notas"][cat]
            if nivel == "investigar" and n is None:
                n = modelos[mid]["notas"][cat_reserva]
            return n

        poblacion = list(ids_cat) + [fb["id"] for fb in FREEBUFF] + [oc["id"] for oc in OPENCODE]
        con_nota = [(mid, valor(mid)) for mid in poblacion if valor(mid) is not None]
        nulos = [mid for mid in poblacion if valor(mid) is None]
        # Los null al final: primero los del catálogo, en el orden que tengan en la
        # lista del nivel en catalogo.json; después los fb:* y los oc:*, en su orden de origen.
        con_nota.sort(key=lambda t: -t[1])
        nulos.sort(key=lambda mid: (0, ids_cat.index(mid)) if mid in ids_cat
                   else (1, orden_fb[mid]) if mid in orden_fb else (2, orden_oc[mid]))
        niveles_out[nivel] = [mid for mid, _ in con_nota] + nulos

    fecha = date.today().isoformat()
    fuente = {
        cat: {"fecha_dato": c["fecha_dato"], "url": c["fuente_url"]}
        for cat, c in ((x["id"], x) for x in categorias["categorias"])
        if cat in LISTAS_CATEGORIAS
    }

    return {"fecha": fecha, "fuente": fuente, "modelos": modelos, "niveles": niveles_out}


def fmt(n):
    return str(n)


def main():
    salida = SALIDA_POR_DEFECTO
    if "--salida" in sys.argv:
        salida = Path(sys.argv[sys.argv.index("--salida") + 1])
    datos = construir()
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for nivel, ids in datos["niveles"].items():
        partes = []
        for mid in ids:
            n = datos["modelos"][mid]["notas"][NIVEL_CATEGORIA[nivel]]
            if nivel == "investigar" and n is None:
                n = datos["modelos"][mid]["notas"]["conocimiento-general"]
            partes.append(f"{mid} {fmt(n)}" if n is not None else mid)
        print(f"{nivel}: {' > '.join(partes)}")


if __name__ == "__main__":
    main()
