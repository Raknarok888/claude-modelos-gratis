"""C13: la estimación de tokens que decide si una petición cabe en un modelo gratis cuenta lo que de verdad se le manda.

El 19-10 se midió: los proveedores gratis recibieron de mediana 41k tokens, pero el router estimaba 172k, porque contaba
las herramientas MCP que `adaptar` quita antes de enviar. Con 172k estimados, GLM-5.3 (190k) solo dejaba ~4k de salida:
la salida máxima registrada fue 4.592 tokens y 46 candidatos se saltaron por «contexto». Sin red: solo funciones.
"""
import sys

import util

sys.path.insert(0, str(util.RAIZ / "router"))
import router as R  # noqa: E402

comprobados = 0

esquema = {"type": "object", "properties": {f"p{i}": {"type": "string", "description": "x" * 400} for i in range(20)}}
mcp = [{"name": f"mcp__higgsfield__h{i}", "description": "d" * 3000, "input_schema": esquema} for i in range(60)]
diferidas = [{"name": f"Diferida{i}", "description": "d" * 3000, "input_schema": esquema, "defer_loading": True}
             for i in range(10)]
propias = [{"name": "Read", "description": "Lee un archivo", "input_schema": {"type": "object", "properties": {}}},
           {"name": "Write", "description": "Escribe un archivo", "input_schema": {"type": "object", "properties": {}}}]
cuerpo = {"model": "libre/codigo", "max_tokens": 32000, "system": "eres un agente",
          "messages": [{"role": "user", "content": "arregla el bug"}], "tools": propias + mcp + diferidas}

completo = R.estimar_tokens(cuerpo)
podado = R.estimar_para(cuerpo, {"formato": "openai"})
sin_poda = R.estimar_para(cuerpo, {"formato": "openai", "podar_herramientas": False})

assert completo > 100_000, f"el cuerpo de prueba debería pesar mucho entero: {completo}"
comprobados += 1
assert podado < 2_000, f"con la poda solo quedan Read y Write: la estimación debe ser pequeña, salió {podado}"
comprobados += 1
assert sin_poda == completo, "un proveedor que no poda recibe todo y se estima todo"
comprobados += 1

# la poda de la estimación es la misma que la del envío
enviado = R.adaptar(cuerpo, {"id": "x", "alias": "x"}, {"formato": "anthropic"})
assert [t["name"] for t in enviado["tools"]] == ["Read", "Write"], enviado.get("tools")
assert abs(R.estimar_tokens(enviado) - podado) < 200, (R.estimar_tokens(enviado), podado)
comprobados += 1

# lo que ve Anthropic: sin búsqueda de herramientas todo cuenta; con ella, las diferidas no
visible = R.estimar_visible(cuerpo)
assert completo - visible > 10_000 and visible > 100_000, (completo, visible)
comprobados += 1

# la caché de Anthropic sale del message_start del stream
cabeza = (b'event: message_start' + bytes([10]) + b'data: {"type":"message_start","message":{"usage":{"input_tokens":2,'
          b'"cache_creation_input_tokens":1500,"cache_read_input_tokens":171000,"output_tokens":1}}}')
assert R.sacar_cache(cabeza, b"") == (171000, 1500), R.sacar_cache(cabeza, b"")
assert R.sacar_cache(b"", b"") == (None, None)
comprobados += 1

print(f"COMPROBADOS {comprobados}")
assert comprobados == 6
