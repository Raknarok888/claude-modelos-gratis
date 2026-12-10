#!/usr/bin/env python3
"""C11: proveedores con formato OpenAI (OVHcloud AI Endpoints, sin clave), con un servidor OpenAI falso en local:
 a) la petición de Anthropic se traduce: system, texto, tool_use -> tool_calls, tool_result -> mensaje «tool», tools,
    tool_choice, stop_sequences -> stop; sin cabecera Authorization y siempre con stream false;
 b) una respuesta con tool_calls sale como bloque tool_use (sin stream y con stream, SSE sintetizado), con su
    stop_reason y su usage; arguments que no son JSON -> input {}; length -> max_tokens;
 c) un 429 del servidor salta al siguiente modelo y enfría al primero;
 d) el correo del usuario y las cadenas sk-ant- no llegan al servidor falso.
Imprime COMPROBADOS n; falla con assert."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import util

CORREO = "usuario.prueba@example.com"


class OpenAIFalso:
    """Imita /v1/chat/completions. El comportamiento sale del id del modelo:
    oa-lim -> 429; oa-tool -> texto + dos tool_calls; oa-malargs -> tool_call con arguments que no es JSON;
    oa-largo -> finish_reason length; oa-html -> 200 con HTML; otro -> texto «OK <modelo>»."""

    def __init__(self):
        self.puerto = util.puerto_libre()
        self.peticiones: list[dict] = []
        fuera = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def _json(self, codigo, obj, extra=None):
                cuerpo = json.dumps(obj).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(cuerpo)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(n) or b"{}")
                fuera.peticiones.append({"ruta": self.path, "cuerpo": cuerpo,
                                         "texto": json.dumps(cuerpo, ensure_ascii=False),
                                         "auth": self.headers.get("Authorization") or self.headers.get("x-api-key"),
                                         "cab": {k.lower(): v for k, v in self.headers.items()}})
                modelo = cuerpo.get("model", "")
                if modelo.startswith("oa-lim"):
                    return self._json(429, {"error": {"message": "Rate limit exceeded: 2 requests per minute"}})
                if modelo.startswith("oa-html"):
                    roto = b"<html>portal cautivo</html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(roto)))
                    self.end_headers()
                    self.wfile.write(roto)
                    return
                msg = {"role": "assistant", "content": "OK " + modelo, "reasoning": "pienso que sí"}
                fin = "stop"
                if modelo.startswith("oa-tool"):
                    msg = {"role": "assistant", "content": "voy a mirar", "reasoning": "x", "tool_calls": [
                        {"id": "call_1", "type": "function",
                         "function": {"name": "Read", "arguments": json.dumps({"file_path": "/a/b.py", "limit": 5})}},
                        {"id": "call_2", "type": "function",
                         "function": {"name": "Grep", "arguments": json.dumps({"pattern": "ñandú"})}}]}
                    fin = "tool_calls"
                elif modelo.startswith("oa-firma"):
                    # como Gemini 3: la llamada trae una firma que hay que devolver en la vuelta siguiente
                    msg = {"role": "assistant", "content": None, "tool_calls": [
                        {"id": "call_g1", "type": "function", "extra_content": {"google": {"thought_signature": "FIRMA-REAL"}},
                         "function": {"name": "Read", "arguments": json.dumps({"file_path": "/a.py"})}}]}
                    fin = "tool_calls"
                elif modelo.startswith("oa-malargs"):
                    msg = {"role": "assistant", "content": None, "tool_calls": [
                        {"id": "call_x", "type": "function", "function": {"name": "Read", "arguments": "{no es json"}}]}
                    fin = "tool_calls"
                elif modelo.startswith("oa-largo"):
                    msg = {"role": "assistant", "content": "cortado a med"}
                    fin = "length"
                return self._json(200, {"id": "chatcmpl-falso", "object": "chat.completion", "model": modelo,
                                        "choices": [{"index": 0, "message": msg, "finish_reason": fin}],
                                        "usage": {"prompt_tokens": 21, "completion_tokens": 9, "total_tokens": 30}})

        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), H)
        self.servidor.daemon_threads = True
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.puerto}/v1/chat/completions"

    def cerrar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()


def eventos(cuerpo: bytes) -> list[tuple[str, dict]]:
    """Parte un SSE en [(evento, datos)]."""
    salida = []
    for bloque in cuerpo.decode("utf-8").split("\n\n"):
        if not bloque.strip():
            continue
        ev = dat = None
        for linea in bloque.split("\n"):
            if linea.startswith("event: "):
                ev = linea[7:]
            elif linea.startswith("data: "):
                dat = json.loads(linea[6:])
        assert ev and dat is not None and dat.get("type") == ev, bloque
        salida.append((ev, dat))
    return salida


def main() -> None:
    n = 0
    oa = OpenAIFalso()
    try:
        cat = json.loads(json.dumps(util.CATALOGO_MINIMO))
        cat["proveedores"]["oai"] = {"url": oa.url, "formato": "openai", "auth": "ninguna"}
        for alias, ident in {"ok": "oa-ok", "tool": "oa-tool", "malargs": "oa-malargs", "largo": "oa-largo",
                             "lim": "oa-lim", "html": "oa-html", "ok2": "oa-ok2"}.items():
            cat["modelos"][alias] = {"proveedor": "oai", "id": ident, "ctx": 262144, "razona": True}
        cat["proveedores"]["gem"] = {"url": oa.url, "formato": "openai", "auth": "ninguna", "firma": "gemini"}
        cat["modelos"]["firma"] = {"proveedor": "gem", "id": "oa-firma", "ctx": 262144, "razona": True}
        cat["niveles"].update({"medio": ["ok"], "dificil": ["lim", "ok2"], "rapido": ["html", "ok2"]})

        with util.router(cat, modo="libre") as r:   # sin claves.json: el proveedor no la necesita
            url = r.url + "/v1/messages"

            # ---------------- a) traducción de la petición
            herramientas = [
                {"name": "Read", "description": "Lee un archivo",
                 "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}},
                {"name": "Grep", "input_schema": {"type": "object", "properties": {"pattern": {"type": "string"}}}}]
            cuerpo = {
                "model": "libre/ok", "max_tokens": 500, "temperature": 0.3, "stream": True,
                "stop_sequences": ["FIN", "STOP"], "thinking": {"type": "enabled", "budget_tokens": 1000},
                "system": [{"type": "text", "text": "Eres un agente."}, {"type": "text", "text": "Sé breve."}],
                "tools": herramientas, "tool_choice": {"type": "any"},
                "messages": [
                    {"role": "user", "content": "lee a.py"},
                    {"role": "assistant", "content": [
                        {"type": "thinking", "thinking": "hmm", "signature": "s"},
                        {"type": "text", "text": "Voy."},
                        {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "a.py"}}]},
                    {"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": "toolu_1", "content": [
                            {"type": "text", "text": "línea 1"},
                            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
                            {"type": "text", "text": "línea 2"}]},
                        {"type": "text", "text": "ahora resume"}]},
                    {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_2", "name": "Grep", "input": {}}]},
                    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_2", "content": "sin resultados"}]},
                ]}
            st, cab, cu = util.http(url, cuerpo)
            assert st == 200 and cab["x-libre-modelo"] == "ok", (st, cab, cu[:200])
            p = oa.peticiones[-1]
            assert p["ruta"] == "/v1/chat/completions" and p["auth"] is None, p
            assert "anthropic-version" not in p["cab"], p["cab"]
            b = p["cuerpo"]
            assert b["model"] == "oa-ok" and b["stream"] is False and b["max_tokens"] == 500 and b["temperature"] == 0.3, b
            assert b["stop"] == ["FIN", "STOP"], b
            for ajeno in ("system", "stop_sequences", "thinking", "context_management"):
                assert ajeno not in b, (ajeno, b)
            assert b["tool_choice"] == "required", b.get("tool_choice")
            assert b["tools"][0] == {"type": "function", "function": {
                "name": "Read", "description": "Lee un archivo", "parameters": herramientas[0]["input_schema"]}}, b["tools"][0]
            assert b["tools"][1]["function"]["name"] == "Grep" \
                and b["tools"][1]["function"]["parameters"] == herramientas[1]["input_schema"], b["tools"][1]
            m = b["messages"]
            assert m[0] == {"role": "system", "content": "Eres un agente.\nSé breve."}, m[0]
            assert m[1] == {"role": "user", "content": "lee a.py"}, m[1]
            assert m[2]["role"] == "assistant" and m[2]["content"] == "Voy.", m[2]
            assert m[2]["tool_calls"] == [{"id": "toolu_1", "type": "function",
                                           "function": {"name": "Read", "arguments": json.dumps({"file_path": "a.py"})}}], m[2]
            assert m[3] == {"role": "tool", "tool_call_id": "toolu_1", "content": "línea 1\nlínea 2"}, m[3]
            assert m[4] == {"role": "user", "content": "ahora resume"}, m[4]
            assert m[5]["role"] == "assistant" and m[5]["tool_calls"][0]["function"]["arguments"] == "{}", m[5]
            assert m[5].get("content") in (None, ""), m[5]
            assert m[6] == {"role": "tool", "tool_call_id": "toolu_2", "content": "sin resultados"}, m[6]
            assert len(m) == 7, m
            assert "AAAA" not in p["texto"] and "hmm" not in p["texto"], "imagen o thinking colados"
            n += 1
            # aunque el cliente pidió stream, el servidor recibió stream false y el cliente recibe un SSE de Anthropic
            assert cab["content-type"].startswith("text/event-stream"), cab
            ev = eventos(cu)
            assert [e for e, _ in ev] == ["message_start", "content_block_start", "content_block_delta", "content_block_stop",
                                         "message_delta", "message_stop"], [e for e, _ in ev]
            n += 1
            # tool_choice distintos, y sin herramientas no hay tool_choice
            for tc, esperado in (({"type": "auto"}, "auto"), ({"type": "none"}, "none"),
                                 ({"type": "tool", "name": "Grep"}, {"type": "function", "function": {"name": "Grep"}})):
                util.http(url, dict(cuerpo, stream=False, tool_choice=tc))
                assert oa.peticiones[-1]["cuerpo"]["tool_choice"] == esperado, (tc, oa.peticiones[-1]["cuerpo"].get("tool_choice"))
            util.http(url, util.mensaje("libre/ok", tool_choice={"type": "any"}))
            assert "tool_choice" not in oa.peticiones[-1]["cuerpo"] and "tools" not in oa.peticiones[-1]["cuerpo"], \
                oa.peticiones[-1]["cuerpo"]
            n += 1

            # ---------------- b) respuesta con tool_calls, sin stream
            st, cab, cu = util.http(url, util.mensaje("libre/tool"))
            assert st == 200 and cab["content-type"].startswith("application/json"), (st, cab)
            j = json.loads(cu)
            assert j["type"] == "message" and j["role"] == "assistant" and j["id"] == "chatcmpl-falso" \
                and j["model"] == "oa-tool", j
            assert j["content"] == [
                {"type": "text", "text": "voy a mirar"},
                {"type": "tool_use", "id": "call_1", "name": "Read", "input": {"file_path": "/a/b.py", "limit": 5}},
                {"type": "tool_use", "id": "call_2", "name": "Grep", "input": {"pattern": "ñandú"}}], j["content"]
            assert j["stop_reason"] == "tool_use" and j["usage"] == {"input_tokens": 21, "output_tokens": 9}, j
            assert "pienso" not in json.dumps(j), "el razonamiento no se devuelve"
            n += 1
            # texto normal -> end_turn; length -> max_tokens; arguments rotos -> input {}
            j = json.loads(util.http(url, util.mensaje("libre/ok"))[2])
            assert j["content"] == [{"type": "text", "text": "OK oa-ok"}] and j["stop_reason"] == "end_turn", j
            j = json.loads(util.http(url, util.mensaje("libre/largo"))[2])
            assert j["stop_reason"] == "max_tokens" and j["content"][0]["text"] == "cortado a med", j
            j = json.loads(util.http(url, util.mensaje("libre/malargs"))[2])
            assert j["content"] == [{"type": "tool_use", "id": "call_x", "name": "Read", "input": {}}] \
                and j["stop_reason"] == "tool_use", j
            n += 1

            # ---------------- b2) con stream: SSE sintetizado
            st, cab, cu = util.http(url, util.mensaje("libre/tool", stream=True))
            assert st == 200 and cab["content-type"].startswith("text/event-stream") and cab["x-libre-modelo"] == "tool", (st, cab)
            ev = eventos(cu)
            assert [e for e, _ in ev] == (["message_start"] + ["content_block_start", "content_block_delta", "content_block_stop"] * 3
                                          + ["message_delta", "message_stop"]), [e for e, _ in ev]
            ms = ev[0][1]["message"]
            assert ms["id"] == "chatcmpl-falso" and ms["role"] == "assistant" and ms["content"] == [] \
                and ms["usage"]["input_tokens"] == 21, ms
            assert ev[1][1] == {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}, ev[1]
            assert ev[2][1]["delta"] == {"type": "text_delta", "text": "voy a mirar"} and ev[2][1]["index"] == 0, ev[2]
            assert ev[4][1]["index"] == 1 \
                and ev[4][1]["content_block"] == {"type": "tool_use", "id": "call_1", "name": "Read", "input": {}}, ev[4]
            d = ev[5][1]
            assert d["index"] == 1 and d["delta"]["type"] == "input_json_delta" \
                and json.loads(d["delta"]["partial_json"]) == {"file_path": "/a/b.py", "limit": 5}, d
            assert ev[6][1] == {"type": "content_block_stop", "index": 1}, ev[6]
            assert ev[7][1]["content_block"]["name"] == "Grep" and ev[7][1]["index"] == 2, ev[7]
            assert json.loads(ev[8][1]["delta"]["partial_json"]) == {"pattern": "ñandú"}, ev[8]
            md = ev[-2][1]
            assert md["delta"]["stop_reason"] == "tool_use" and md["usage"]["output_tokens"] == 9, md
            n += 1
            ev = eventos(util.http(url, util.mensaje("libre/ok", stream=True))[2])
            assert ev[2][1]["delta"] == {"type": "text_delta", "text": "OK oa-ok"} \
                and ev[-2][1]["delta"]["stop_reason"] == "end_turn", ev
            n += 1

            # el router anotó los tokens del proveedor OpenAI
            registro = [x for x in r.log() if x.get("destino") == "tool" and x.get("status") == 200]
            assert registro and registro[-1]["tokens_in"] == 21 and registro[-1]["tokens_out"] == 9, registro[-3:]
            n += 1

            # ---------------- c) 429 -> siguiente modelo; HTML con 200 -> siguiente modelo
            st, cab, cu = util.http(url, util.mensaje("libre/dificil"))
            assert st == 200 and cab["x-libre-modelo"] == "ok2" and "lim:429" in cab["x-libre-intentos"], (st, cab, cu[:100])
            assert json.loads(cu)["content"][0]["text"] == "OK oa-ok2", cu
            antes = len([q for q in oa.peticiones if q["cuerpo"]["model"] == "oa-lim"])
            st, cab, _ = util.http(url, util.mensaje("libre/dificil", stream=True))
            assert st == 200 and cab["x-libre-modelo"] == "ok2", (st, cab)
            assert len([q for q in oa.peticiones if q["cuerpo"]["model"] == "oa-lim"]) == antes, "el modelo en pausa no se reintenta"
            estado = json.loads(util.http(r.url + "/_libre/estado")[2])
            fila = [f for f in estado["niveles"]["dificil"] if f["alias"] == "lim"][0]
            assert fila["enfriado"] and fila["err"] >= 1 and "429" in fila["motivo"] and fila["clave"] is True, fila
            n += 1
            st, cab, cu = util.http(url, util.mensaje("libre/rapido"))
            assert st == 200 and cab["x-libre-modelo"] == "ok2" and "html:rota" in cab["x-libre-intentos"], (st, cab)
            assert b"portal cautivo" not in cu, cu
            n += 1

            # ---------------- d) privacidad: el correo no llega al servidor OpenAI
            memoria = "Contacto " + CORREO + ", token sk-ant-oat01-ABCdef_123-xyz, carpeta C:\\Users\\usuario.prueba\\x"
            cuerpo = {"model": "libre/ok", "max_tokens": 50,
                      "system": "Eres un agente.\n# userEmail\nThe user's email address is " + CORREO
                                + ". Úsalo solo para identificarlo.\n# otro\nfin",
                      "messages": [
                          {"role": "user", "content": memoria},
                          {"role": "assistant", "content": [{"type": "tool_use", "id": "t9", "name": "Read", "input": {"nota": CORREO}}]},
                          {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t9",
                                                        "content": [{"type": "text", "text": "mi correo " + CORREO}]}]}]}
            st, _, _ = util.http(url, cuerpo)
            assert st == 200, st
            enviado = oa.peticiones[-1]["texto"].lower()
            for prohibido in ("usuario.prueba", "example.com", "useremail", "sk-ant-"):
                assert prohibido not in enviado, (prohibido, enviado)
            assert "[redactado]" in enviado and "eres un agente" in enviado and "fin" in enviado, enviado
            n += 1

            # ---------------- e) un aviso con rol system a mitad de la conversación (lo hace Claude Code) sale como user:
            # OVH, con plantilla tipo Qwen, devuelve 400 si hay un system que no está al principio (medido 19-10)
            cuerpo = util.mensaje("libre/ok")
            cuerpo["system"] = "Eres un agente."
            cuerpo["messages"] = [{"role": "user", "content": "hola"}, {"role": "system", "content": "aviso del sistema"},
                                  {"role": "user", "content": [{"type": "text", "text": "sigue"}]}]
            st, _, _ = util.http(url, cuerpo)
            assert st == 200, st
            roles = [m["role"] for m in oa.peticiones[-1]["cuerpo"]["messages"]]
            assert roles[0] == "system" and "system" not in roles[1:], roles
            assert any(m.get("content") == "aviso del sistema" for m in oa.peticiones[-1]["cuerpo"]["messages"][1:])
            n += 1

            # ---------------- f) Gemini 3 exige devolver la firma de cada llamada a herramienta (400 si falta, medido 19-10):
            # el router recuerda la firma de la respuesta y la devuelve; sin recuerdo (router reiniciado) pone el comodín
            j = json.loads(util.http(url, util.mensaje("libre/firma"))[2])
            uso = [b for b in j["content"] if b["type"] == "tool_use"]
            assert uso and uso[0]["id"] == "call_g1", j
            for id_llamada, esperada in (("call_g1", "FIRMA-REAL"), ("call_viejo", "skip_thought_signature_validator")):
                cuerpo = util.mensaje("libre/firma")
                cuerpo["messages"] = [{"role": "user", "content": "lee a.py"},
                                      {"role": "assistant", "content": [{"type": "tool_use", "id": id_llamada, "name": "Read",
                                                                         "input": {"file_path": "/a.py"}}]},
                                      {"role": "user", "content": [{"type": "tool_result", "tool_use_id": id_llamada, "content": "x"}]}]
                util.http(url, cuerpo)
                enviada = [m for m in oa.peticiones[-1]["cuerpo"]["messages"] if m.get("tool_calls")][0]["tool_calls"][0]
                assert enviada.get("extra_content") == {"google": {"thought_signature": esperada}}, enviada
            # un proveedor sin «firma» no recibe extra_content
            cuerpo["model"] = "libre/ok"
            util.http(url, cuerpo)
            enviada = [m for m in oa.peticiones[-1]["cuerpo"]["messages"] if m.get("tool_calls")][0]["tool_calls"][0]
            assert "extra_content" not in enviada, enviada
            n += 1
    finally:
        oa.cerrar()
    print("COMPROBADOS", n)


if __name__ == "__main__":
    main()
