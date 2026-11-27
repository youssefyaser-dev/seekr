"""Small HTTP server: JSON API plus a static search page. Standard library only."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .index import Index, QueryError

STATIC = os.path.join(os.path.dirname(__file__), "static")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}


def make_handler(index: Index):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, status, data):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            one = lambda k, d="": qs.get(k, [d])[0]
            if url.path == "/api/search":
                try:
                    limit = max(1, min(50, int(one("limit", "10"))))
                    offset = max(0, int(one("offset", "0")))
                except ValueError:
                    return self._json(400, {"error": "limit and offset must be integers"})
                try:
                    return self._json(200, index.search(one("q"), limit, offset, facets=("category", "size")))
                except QueryError as exc:
                    return self._json(400, {"error": str(exc)})
            if url.path == "/api/suggest":
                return self._json(200, {"suggestions": index.suggest(one("q")[-30:])})
            if url.path == "/api/stats":
                return self._json(200, index.stats())
            if url.path.startswith("/api/doc/"):
                d = index.docs.get(url.path[9:])
                return self._json(200, {"id": url.path[9:], **d}) if d else self._json(404, {"error": "not found"})
            name = "index.html" if url.path == "/" else url.path.lstrip("/")
            path = os.path.realpath(os.path.join(STATIC, name))
            if not path.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(path):
                return self._json(404, {"error": "not found"})
            data = open(path, "rb").read()
            self.send_response(200)
            self.send_header("content-type", TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def serve(index, host="127.0.0.1", port=8400):
    srv = ThreadingHTTPServer((host, port), make_handler(index))
    print(f"Seekr on http://{host}:{port}")
    srv.serve_forever()
