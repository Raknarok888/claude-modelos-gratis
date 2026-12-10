#!/usr/bin/env python3
"""C3: la escalera de modelos de freebuff elige el mejor gratis que cabe en las horas que quedan, salta los de
pago y los descartados por rechazo. Sin red. Imprime COMPROBADOS n; falla con assert."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "freebuff"))
import fb  # noqa: E402

n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


# Catálogo medido el 22-10 en la capa gratis.
CAT = {
    "Nemotron 3.5 Lightning": 0, "Glyph Cluster": 0, "Solar Pro 4": 0, "Solar Mini 4": 0,
    "DeepSeek V4.1 Flash": 3, "DeepSeek V4.1 Flash Fast": fb.PAGO, "GLM 5.3 Flash": 4,
    "MiMo v2.6 Flash Fast": 2, "MiMo v2.6 Flash Slow": 1, "GPT-6.1 Sol": fb.PAGO, "Gemini 4 Argon": fb.PAGO,
    "Claude Haiku 5.5": fb.PAGO,
}

ok(fb.elegir_modelo(CAT, 5, []) == "GLM 5.3 Flash", "5 h: GLM")
ok(fb.elegir_modelo(CAT, 4, []) == "GLM 5.3 Flash", "4 h: GLM cabe justo")
ok(fb.elegir_modelo(CAT, 3, []) == "DeepSeek V4.1 Flash", "3 h: DeepSeek")
ok(fb.elegir_modelo(CAT, 1, []) == "Glyph Cluster", "1 h: salta a sin coste")
ok(fb.elegir_modelo(CAT, 0, []) == "Glyph Cluster", "0 h: sin coste")
ok(fb.elegir_modelo(CAT, None, []) == "GLM 5.3 Flash", "horas desconocidas: el primero")
ok(fb.elegir_modelo(CAT, 5, ["GLM 5.3 Flash"]) == "DeepSeek V4.1 Flash", "GLM rechazado: DeepSeek")
ok(fb.elegir_modelo(CAT, 5, {"GLM 5.3 Flash": "Not enough hours", "DeepSeek V4.1 Flash": "x"}) == "Glyph Cluster",
   "descartados como dict")
ok(fb.elegir_modelo(CAT, 5, fb.ESCALERA) is None, "todos descartados: ninguno")

# Paid nunca, ni con todas las horas del mundo.
pago = {m: fb.PAGO for m in fb.ESCALERA}
ok(fb.elegir_modelo(pago, 1000, []) is None, "todo de pago: ninguno")
mezcla = dict(pago, **{"MiMo v2.6 Flash Slow": 1})
ok(fb.elegir_modelo(mezcla, 1000, []) == "MiMo v2.6 Flash Slow", "solo el que no es de pago")
for h in (0, 1, 3, 5, 100, None):
    m = fb.elegir_modelo(CAT, h, [])
    ok(m is not None and CAT[m] != fb.PAGO, f"{h} h: nunca de pago ({m})")

# Un modelo de la escalera que no sale en el catálogo se salta; uno fuera de la escalera no se elige.
sin_glm = {k: v for k, v in CAT.items() if k != "GLM 5.3 Flash"}
ok(fb.elegir_modelo(sin_glm, 5, []) == "DeepSeek V4.1 Flash", "GLM ausente")
ok(fb.elegir_modelo({"Solar Mini 4": 0}, 5, []) is None, "Solar Mini no está en la escalera")
ok(fb.ESCALERA[0] == "GLM 5.3 Flash" and fb.ESCALERA[-1] == "MiMo v2.6 Flash Slow" and len(fb.ESCALERA) == 7,
   "orden de la escalera")

print("COMPROBADOS", n)
