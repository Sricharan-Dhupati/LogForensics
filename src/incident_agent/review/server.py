"""Loopback-only, single operator demo. No operational endpoints."""

import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from incident_agent.review.workflow import Decision, review, saved_reviews


def create_server(root, port):
    cases = ["demo", *sorted(p.stem for p in Path("scenarios").glob("*.json") if p.stem.isdigit())]
    page = Path(__file__).with_name("desk.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body="", kind="application/json"):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'nonce-"
                + server.token
                + "'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def route(self, write=False):
            if "http://" + self.headers.get("Host", "") != server.origin:
                return self.send(403)
            if not write and self.path == "/":
                return self.send(
                    200,
                    page.replace("__TOKEN__", server.token)
                    .replace("__CASES__", json.dumps(cases))
                    .replace("__SAVED__", json.dumps(saved_reviews(root, cases))),
                    "text/html",
                )
            replay = re.fullmatch("/replay/(demo|[0-9]+)/([1-9][0-9]*)", self.path)
            if replay and not write and replay[1] in cases:
                path = Path(root) / replay[1] / ("v" + replay[2]) / "replay.html"
                if not path.is_file():
                    return self.send(404)
                return self.send(
                    200,
                    path.read_text(encoding="utf-8").replace(
                        "<script>", f'<script nonce="{server.token}">'
                    ),
                    "text/html",
                )
            matched = re.fullmatch("/api/(demo|[0-9]+)", self.path)
            if not matched or matched[1] not in cases:
                return self.send(404)
            choice = None
            try:
                if write:
                    if (
                        self.headers.get("Origin") != server.origin
                        or self.headers.get("X-Review") != server.token
                        or self.headers.get_content_type() != "application/json"
                    ):
                        return self.send(403)
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 8192:
                        return self.send(400)
                    choice = Decision.model_validate_json(self.rfile.read(size))
                result = review(matched[1], root, choice)
            except (ValueError, TypeError):
                return self.send(409)
            return self.send(200, result.model_dump_json())

        def do_GET(self):
            self.route()

        def do_POST(self):
            self.route(True)

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.token = secrets.token_urlsafe(32)
    server.origin = "http://127.0.0.1:" + str(server.server_address[1])
    return server


def serve(root, port):
    with create_server(root, port) as server:
        print("Local review desk", server.origin, flush=True)
        server.serve_forever()
