"""Real TCP HTTP server for the checkout service.

ThreadingHTTPServer listens on a socket and delegates every route to
CheckoutApi, which in turn calls the engine instance supplied by the
factory. The factory is injected so the server never constructs its
own business state: whichever engine implementation the workspace
carries is the one answering carts, quotes, orders and callbacks.
The health route measures PostgreSQL with SELECT 1 and Redis with
PING whenever those services are configured.
"""

import json
import os
import pathlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

from checkout.cache_adapter import RedisCache
from checkout.db_adapter import PostgresStore
from checkout.http_api import CheckoutApi


def build_handler(api):
    class CheckoutRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return

        def _dispatch(self, method):
            parsed = urlparse(self.path)
            body = {}
            for key, value in parse_qsl(parsed.query):
                body[key] = value
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b""
            if raw:
                try:
                    decoded = json.loads(raw.decode("utf-8"))
                except ValueError:
                    return self._send(400, {"error": "bad_json"})
                if isinstance(decoded, dict):
                    body.update(decoded)
            status, payload = api.handle(method, parsed.path, body)
            return self._send(status, payload)

        def _send(self, status, payload):
            data = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return status

        def do_GET(self):
            return self._dispatch("GET")

        def do_POST(self):
            return self._dispatch("POST")

    return CheckoutRequestHandler


def make_server(host, port, engine_factory):
    engine = engine_factory()
    api = CheckoutApi(engine)
    server = ThreadingHTTPServer((host, int(port)), build_handler(api))
    server.daemon_threads = True
    server.checkout_engine = engine
    server.checkout_api = api
    return server


def catalog_path():
    configured = os.environ.get("CATALOG_PATH")
    candidates = []
    if configured:
        candidates.append(pathlib.Path(configured))
    here = pathlib.Path(__file__).resolve()
    candidates.append(here.parents[2] / "fixtures" / "catalog.json")
    candidates.append(pathlib.Path("/app/fixtures/catalog.json"))
    candidates.append(pathlib.Path.cwd() / "fixtures" / "catalog.json")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def load_catalog():
    return json.loads(catalog_path().read_text(encoding="utf-8"))


def serve_from_env():
    from checkout.engine import CheckoutEngine

    catalog = load_catalog()
    engine = CheckoutEngine(catalog, now=int(os.environ.get("CHECKOUT_NOW", "1700000000")))
    engine.sync_catalog_to_infra()
    host = os.environ.get("API_HOST", "0.0.0.0")
    port = int(os.environ.get("API_PORT", "8080"))
    server = make_server(host, port, lambda: engine)
    print("checkout api listening on %s:%d" % (host, port), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def probe_infra():
    return {
        "postgres": PostgresStore.from_env().ping(),
        "redis": RedisCache.from_env().ping(),
    }
