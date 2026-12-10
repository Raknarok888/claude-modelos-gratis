"""Utilidades de las pruebas: arrancar el router, un destino falso con forma Anthropic y llamadas HTTP."""
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parent.parent
ROUTER = RAIZ / "router" / "router.py"

CATALOGO_MINIMO = {
    "version": 0,
    "config": {"timeout_s": 30, "margen_contexto": 0.92},
    "proveedores": {},
    "modelos": {},
    "niveles": {"dificil": [], "medio": [], "rapido": []},
    "alias_claude": {"opus": "dificil", "fable": "dificil", "sonnet": "medio", "haiku": "rapido"},
}


def puerto_libre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def esperar(url: str, seg: int = 20) -> dict:
    t0 = time.time()
    while time.time() - t0 < seg:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(0.3)
    raise AssertionError("no arrancó: " + url)


def http(url: str, cuerpo=None, cab=None, metodo=None, timeout: float = 30):
    """Devuelve (status, cabeceras en minúsculas, bytes). No lanza por 4xx/5xx."""
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method=metodo or ("POST" if datos is not None else "GET"),
                                 headers=dict({"Content-Type": "application/json"}, **(cab or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def sse(evento: str, datos: dict) -> bytes:
    return ("event: %s\ndata: %s\n\n" % (evento, json.dumps(datos))).encode("utf-8")


class DestinoFalso:
    """Imita un proveedor con forma Anthropic. El comportamiento sale del id del modelo:
    lim-*   -> 429 con Retry-After 2
    caido-* -> 500
    roto-*  -> 200 con HTML; vacio-* -> 200 con JSON sin content
    chunk-*/sinct-* -> stream bueno en chunked (sinct sin text/event-stream); sseroto-*/ssevacio-* -> stream roto/vacío
    clave-* -> 401
    otro    -> 200 con el texto "OK <modelo>" (en SSE si stream es true)."""

    def __init__(self):
        self.puerto = puerto_libre()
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
                modelo = cuerpo.get("model", "")
                fuera.peticiones.append({
                    "modelo": modelo, "ruta": self.path, "claves": sorted(cuerpo),
                    "auth": bool(self.headers.get("Authorization") or self.headers.get("x-api-key")),
                    "tools": [t.get("name") for t in cuerpo.get("tools", [])],
                    "max_tokens": cuerpo.get("max_tokens"), "tiene_beta": "anthropic-beta" in self.headers,
                    "bloques": sorted({str(b.get("type")) for m in cuerpo.get("messages", []) if isinstance(m.get("content"), list)
                                       for b in m["content"] if isinstance(b, dict)}),
                    "texto": json.dumps(cuerpo.get("messages", []), ensure_ascii=False)[:20000]
                             + json.dumps(cuerpo.get("system", ""), ensure_ascii=False)[:5000]})
                if modelo.startswith("ctx-"):
                    return self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message":
                                      "This model's maximum context length is 1000 tokens. However, you requested 5000 tokens (4000 in the messages, 1000 in the completion). Please reduce the length of the messages or completion."}})
                if modelo.startswith("mal-"):
                    return self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "invalid parameter: foo is not supported"}})
                if modelo.startswith("corte-"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write(sse("message_start", {"type": "message_start", "message": {
                        "id": "msg_corte", "type": "message", "role": "assistant", "model": modelo, "content": [],
                        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 11, "output_tokens": 1}}}))
                    self.wfile.flush()
                    return  # cierra sin message_stop
                if modelo.startswith("roto-"):  # 200 pero con una página web, no una respuesta de modelo
                    roto = b"<html><body>portal cautivo: esto no es una respuesta de modelo</body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(roto)))
                    self.end_headers()
                    self.wfile.write(roto)
                    return
                if modelo.startswith(("chunk-", "sinct-", "sseroto-", "ssevacio-")):
                    # stream con Transfer-Encoding: chunked, como Ollama Cloud (medido: text/event-stream + chunked)
                    ct = "application/octet-stream" if modelo.startswith("sinct-") else "text/event-stream"
                    self.send_response(200)
                    self.send_header("Content-Type", ct)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    if modelo.startswith("sseroto-"):
                        trozos = [b"<html><body>portal cautivo</body></html>"]
                    elif modelo.startswith("ssevacio-"):
                        trozos = []
                    else:
                        trozos = [sse("message_start", {"type": "message_start", "message": {
                                      "id": "msg_c", "type": "message", "role": "assistant", "model": modelo, "content": [],
                                      "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 11, "output_tokens": 1}}}),
                                  sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                              "delta": {"type": "text_delta", "text": "OK " + modelo}}),
                                  sse("message_stop", {"type": "message_stop"})]
                    for t in trozos:
                        self.wfile.write(b"%x\r\n" % len(t) + t + b"\r\n")
                        self.wfile.flush()
                    self.wfile.write(b"0\r\n\r\n")
                    return
                if modelo.startswith("vacio-"):  # 200 con JSON válido pero sin «content»
                    return self._json(200, {"ok": True})
                if modelo.startswith("dias-"):
                    return self._json(429, {"error": {"message": "Rate limit exceeded: free-models-per-day."}},
                                      {"X-RateLimit-Reset": str(int(time.time() + 1800))})
                if modelo.startswith("dia-"):
                    return self._json(429, {"error": {"message": "Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day"}},
                                      {"X-RateLimit-Reset": str(int((time.time() + 7200) * 1000))})
                if modelo.startswith("lim-"):
                    return self._json(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "límite falso"}},
                                      {"Retry-After": "2"})
                if modelo.startswith("caido-"):
                    return self._json(500, {"type": "error", "error": {"type": "api_error", "message": "caído falso"}})
                if modelo.startswith("clave-"):
                    return self._json(401, {"type": "error", "error": {"type": "authentication_error", "message": "clave falsa"}})
                if modelo.startswith("tope-") and (cuerpo.get("max_tokens") or 0) > 1000:
                    return self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message":
                                      "max_tokens (%d) exceeds model's maximum output tokens (1000) for model %s" % (cuerpo["max_tokens"], modelo)}})
                if modelo.startswith("cfg-") and any(
                        isinstance(b, dict) and b.get("type") == "configuration_update"
                        for m in cuerpo.get("messages", []) if isinstance(m.get("content"), list) for b in m["content"]):
                    return self._json(400, {"type": "error", "error": {"type": "invalid_request_error", "message":
                                      "Mid-conversation reasoning effort (configuration_update) is not supported on x."}})
                texto = "OK " + modelo
                if cuerpo.get("stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    w = self.wfile
                    w.write(sse("message_start", {"type": "message_start", "message": {
                        "id": "msg_falso", "type": "message", "role": "assistant", "model": modelo, "content": [],
                        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 11, "output_tokens": 1}}}))
                    w.write(sse("content_block_start", {"type": "content_block_start", "index": 0,
                                                        "content_block": {"type": "text", "text": ""}}))
                    w.write(sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                        "delta": {"type": "text_delta", "text": texto}}))
                    w.write(sse("content_block_stop", {"type": "content_block_stop", "index": 0}))
                    w.write(sse("message_delta", {"type": "message_delta",
                                                  "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                                  "usage": {"output_tokens": 7}}))
                    w.write(sse("message_stop", {"type": "message_stop"}))
                    w.flush()
                    return
                return self._json(200, {"id": "msg_falso", "type": "message", "role": "assistant", "model": modelo,
                                        "content": [{"type": "text", "text": texto}], "stop_reason": "end_turn",
                                        "stop_sequence": None, "usage": {"input_tokens": 11, "output_tokens": 7}})

        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), H)
        self.servidor.daemon_threads = True
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.puerto}/v1/messages"

    def cerrar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()


class AnthropicFalso:
    """Imita api.anthropic.com. modo: 'ok' contesta 200; 'limite' da 429 con mensaje de uso del plan agotado;
    'ritmo' da 429 por límite de peticiones por minuto (no es agotamiento)."""

    def __init__(self):
        self.puerto = puerto_libre()
        self.modo = "ok"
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
                fuera.peticiones.append({"modelo": cuerpo.get("model"), "ruta": self.path,
                                         "auth": self.headers.get("Authorization", "")[:13]})
                if fuera.modo == "limite":
                    return self._json(429, {"type": "error", "error": {"type": "rate_limit_error",
                                      "message": "Claude usage limit reached. Your limit will reset at 3pm (America/New_York)."}})
                if fuera.modo == "ritmo":
                    return self._json(429, {"type": "error", "error": {"type": "rate_limit_error",
                                      "message": "This request would exceed the rate limit for your organization of 50 requests per minute."}},
                                      {"retry-after": "1"})
                return self._json(200, {"id": "msg_anthropic_falso", "type": "message", "role": "assistant",
                                        "model": cuerpo.get("model"), "content": [{"type": "text", "text": "OK anthropic"}],
                                        "stop_reason": "end_turn", "stop_sequence": None,
                                        "usage": {"input_tokens": 5, "output_tokens": 3}})

        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), H)
        self.servidor.daemon_threads = True
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def cerrar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()


def catalogo_con_destino(destino: DestinoFalso, modelos: dict, niveles: dict, ctx: dict | None = None) -> dict:
    """Catálogo de prueba: todos los modelos viven en el proveedor falso. modelos = {alias: id_en_el_destino}."""
    cat = json.loads(json.dumps(CATALOGO_MINIMO))
    cat["proveedores"]["falso"] = {"url": destino.url, "auth": "xapikey", "clave": {"claves_json": "falso"}}
    for alias, ident in modelos.items():
        cat["modelos"][alias] = {"proveedor": "falso", "id": ident, "ctx": (ctx or {}).get(alias, 0), "razona": True}
    cat["niveles"].update(niveles)
    return cat


@contextlib.contextmanager
def router(catalogo: dict | None = None, modo: str = "libre", claves: dict | None = None,
           entorno: dict | None = None, auto: bool = False):
    tmp = Path(tempfile.mkdtemp(prefix="ml_test_"))
    home = tmp / "home"
    home.mkdir()
    if claves:
        (home / "claves.json").write_text(json.dumps(claves), encoding="utf-8")
    ruta_cat = tmp / "catalogo.json"
    ruta_cat.write_text(json.dumps(catalogo or CATALOGO_MINIMO), encoding="utf-8")
    puerto = puerto_libre()
    env = dict(os.environ, MODELOS_LIBRES_HOME=str(home), **(entorno or {}))
    orden = [sys.executable, str(ROUTER), "--puerto", str(puerto), "--catalogo", str(ruta_cat)]
    if modo:
        orden += ["--modo", modo]
    if auto:
        orden.append("--auto")
    proc = subprocess.Popen(orden, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def log():
        ruta = home / "peticiones.jsonl"
        if not ruta.exists():
            return []
        return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()]

    try:
        esperar(f"http://127.0.0.1:{puerto}/_libre/salud")
        yield SimpleNamespace(puerto=puerto, url=f"http://127.0.0.1:{puerto}", home=str(home), tmp=tmp, log=log, env=env)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def mensaje(modelo: str, texto: str = "hola", **extra) -> dict:
    cuerpo = {"model": modelo, "max_tokens": 64, "messages": [{"role": "user", "content": texto}]}
    cuerpo.update(extra)
    return cuerpo
