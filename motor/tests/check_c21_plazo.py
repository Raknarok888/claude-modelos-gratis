#!/usr/bin/env python3
"""C21: plazo de primer byte separado del de lectura entre trozos.

 a) un proveedor mudo (ni cabeceras) se abandona al pasar el plazo de primer byte y sirve el siguiente;
 b) uno que manda las cabeceras del stream y luego calla también se abandona por el primer byte;
 c) un stream lento que dura más que los dos plazos, pero va soltando trozos, no se corta;
 d) por defecto el primer byte es 90 s y la lectura la de timeout_s; config y entorno los cambian.
Plazos acortados por entorno (primer byte 2 s, lectura 3 s) para que el check dure menos de 30 s.
Imprime COMPROBADOS n; falla con assert."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import util

sys.path.insert(0, str(util.RAIZ / "router"))
import router as R  # noqa: E402

PRIMER = 2
LECTURA = 3
TROZOS = 7          # uno por segundo: el stream dura ~7 s, más que los dos plazos
CALLADO_S = 12      # lo que se quedan callados los mudos (más que cualquier plazo del check)


class Falso:
    """mudo-*: lee la petición y no contesta nada; mudocab-*: cabeceras de stream y silencio;
    goteo-*: stream SSE con un trozo por segundo; otro: 200 normal."""

    def __init__(self):
        self.puerto = util.puerto_libre()
        self.peticiones: list[str] = []
        fuera = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(n) or b"{}")
                modelo = cuerpo.get("model", "")
                fuera.peticiones.append(modelo)
                if modelo.startswith("mudo-"):
                    time.sleep(CALLADO_S)
                    return
                if modelo.startswith(("mudocab-", "goteo-")):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.flush()
                    if modelo.startswith("mudocab-"):
                        time.sleep(CALLADO_S)
                        return
                    w = self.wfile
                    w.write(util.sse("message_start", {"type": "message_start", "message": {
                        "id": "msg_g", "type": "message", "role": "assistant", "model": modelo, "content": [],
                        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 1}}}))
                    w.write(util.sse("content_block_start", {"type": "content_block_start", "index": 0,
                                                             "content_block": {"type": "text", "text": ""}}))
                    w.flush()
                    for i in range(TROZOS):
                        time.sleep(1)
                        w.write(util.sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                                 "delta": {"type": "text_delta", "text": f"t{i} "}}))
                        w.flush()
                    w.write(util.sse("content_block_stop", {"type": "content_block_stop", "index": 0}))
                    w.write(util.sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn",
                                                       "stop_sequence": None}, "usage": {"output_tokens": 9}}))
                    w.write(util.sse("message_stop", {"type": "message_stop"}))
                    w.flush()
                    return
                datos = json.dumps({"id": "msg_ok", "type": "message", "role": "assistant", "model": modelo,
                                    "content": [{"type": "text", "text": "OK " + modelo}], "stop_reason": "end_turn",
                                    "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 2}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

        self.servidor = ThreadingHTTPServer(("127.0.0.1", self.puerto), H)
        self.servidor.daemon_threads = True
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.puerto}/v1/messages"

    def cerrar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()


def main() -> None:
    n = 0
    t_check = time.time()

    # d. los plazos por defecto y quién manda
    assert R.plazos({}, {}) == (90.0, 300.0), R.plazos({}, {})
    assert R.plazos({"timeout_s": 120, "primer_byte_s": 45}, {}) == (45.0, 120.0)
    assert R.plazos({"primer_byte_s": 45}, {"MODELOS_LIBRES_PRIMER_BYTE_S": "2", "MODELOS_LIBRES_LECTURA_S": "3"}) == (2.0, 3.0)
    n += 1

    falso = Falso()
    try:
        cat = util.catalogo_con_destino(falso, {"mudo": "mudo-1", "mudocab": "mudocab-1", "ok": "ok-1",
                                                "goteo": "goteo-1"},
                                        {"medio": ["mudo", "ok"], "cab": ["mudocab", "ok"], "lento": ["goteo", "ok"]})
        entorno = {"MODELOS_LIBRES_PRIMER_BYTE_S": str(PRIMER), "MODELOS_LIBRES_LECTURA_S": str(LECTURA)}
        with util.router(cat, claves={"falso": "k"}, entorno=entorno) as r:
            # a. mudo: se abandona a los ~2 s y sirve el siguiente
            t0 = time.time()
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            dt = time.time() - t0
            assert st == 200 and cab["x-libre-modelo"] == "ok", (st, cab, cuerpo[:200])
            assert "mudo:red-" in cab["x-libre-intentos"], cab["x-libre-intentos"]
            assert PRIMER - 0.5 <= dt < PRIMER + 2, dt
            n += 1

            # b. cabeceras y silencio: también se abandona por el primer byte (no espera la lectura de 3 s... ni 300)
            t0 = time.time()
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/cab", stream=True))
            dt = time.time() - t0
            assert st == 200 and cab["x-libre-modelo"] == "ok", (st, cab, cuerpo[:200])
            assert "mudocab:" in cab["x-libre-intentos"], cab["x-libre-intentos"]
            assert dt < PRIMER + 2, dt
            n += 1

            # c. goteo: ~7 s de stream con un trozo por segundo; no se corta y llega entero
            t0 = time.time()
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/lento", stream=True))
            dt = time.time() - t0
            assert st == 200 and cab["x-libre-modelo"] == "goteo", (st, cab)
            assert dt >= TROZOS - 1 and b"message_stop" in cuerpo and b"t6 " in cuerpo, (dt, cuerpo[-300:])
            fila = [x for x in r.log() if x.get("destino") == "goteo"][-1]
            assert fila["status"] == 200, fila
            n += 1
    finally:
        falso.cerrar()
    total = time.time() - t_check
    assert total < 30, f"el check tardó {total:.1f} s"
    print(f"COMPROBADOS {n} ({total:.1f} s)")
    assert n == 4, n


if __name__ == "__main__":
    main()
