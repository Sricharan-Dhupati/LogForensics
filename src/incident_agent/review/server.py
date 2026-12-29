"""Loopback-only, single operator demo. No operational endpoints."""

import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from incident_agent.config import Settings
from incident_agent.connectors.enterprise import targets
from incident_agent.connectors.uploads import Invalid, ingest, uploads
from incident_agent.graph.build import PlannerUnavailable
from incident_agent.review.enterprise import investigate_upload
from incident_agent.review.workflow import Decision, review, saved_reviews


def create_server(root, port):
    cases = ["demo", *sorted(p.stem for p in Path("scenarios").glob("*.json") if p.stem.isdigit())]
    cases.extend(uploads(root))
    page = Path(__file__).with_name("desk.html").read_text(encoding="utf-8")

    live_root = Path(root) / ("gemini-strict" if Settings().IA_STRICT else "gemini")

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

        def stream(self, case, folder, choice, live):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

            def send_line(**fields):
                try:
                    self.wfile.write((json.dumps(fields) + "\n").encode())
                    self.wfile.flush()
                except OSError:
                    # Complete the checkpoint even if a tab closes mid-decision.
                    pass

            def emit(stage, detail):
                send_line(stage=stage, detail=detail)

            try:
                if (
                    live
                    and not Settings().GEMINI_API_KEY
                    and (
                        (choice and choice.action == "revise")
                        or case not in saved_reviews(folder, [case])
                    )
                ):
                    return send_line(error="Set GEMINI_API_KEY on the server or use local rules.")
                result = review(case, folder, choice, live=live, emit=emit)
            except PlannerUnavailable as exc:
                return send_line(error=str(exc))
            except (ValueError, TypeError):
                return send_line(error="Review unavailable or outdated. Reload the saved case.")
            except Exception:
                return send_line(
                    error="Investigation interrupted. Reopen the case to check its saved state."
                )
            send_line(result=result.model_dump(mode="json"))

        def route(self, write=False):
            if "http://" + self.headers.get("Host", "") != server.origin:
                return self.send(403)
            if not write and self.path == "/benchmarks":
                path = Path("outputs/benchmarks.json")
                if not path.is_file():
                    return self.send(404)
                return self.send(200, path.read_text(encoding="utf8"))
            if not write and self.path == "/":
                return self.send(
                    200,
                    page.replace("__TOKEN__", server.token)
                    .replace("__CASES__", json.dumps(cases))
                    .replace("__LIVE__", json.dumps(saved_reviews(live_root, cases)))
                    .replace("__SAVED__", json.dumps(saved_reviews(root, cases))),
                    "text/html",
                )
            replay = re.fullmatch(
                "/replay/(demo|[0-9]+|u[a-f0-9]{20})/([1-9][0-9]*)(/gemini)?", self.path
            )
            if replay and not write and replay[1] in cases:
                path = (
                    (live_root if replay[3] else Path(root))
                    / replay[1]
                    / ("v" + replay[2])
                    / "replay.html"
                )
                if not path.is_file():
                    return self.send(404)
                return self.send(
                    200,
                    path.read_text(encoding="utf-8").replace(
                        "<script>", f'<script nonce="{server.token}">'
                    ),
                    "text/html",
                )
            matched = re.fullmatch("/api/(demo|[0-9]+|u[a-f0-9]{20})", self.path)
            stream = (
                re.fullmatch("/stream/(demo|[0-9]+|u[a-f0-9]{20})/(local|gemini)", self.path)
                if write
                else None
            )
            enterprise = re.fullmatch("/enterprise/(u[a-f0-9]{20})", self.path) if write else None
            matched = enterprise or stream or matched
            upload = write and self.path == "/upload"
            if not upload and (not matched or matched[1] not in cases):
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
                    if upload:
                        if not 0 < size <= 3 * 1048576:
                            return self.send(413)
                        try:
                            preview = ingest(self.rfile.read(size), root)
                        except Invalid as exc:
                            return self.send(400, json.dumps({"error": str(exc)}))
                        cases.extend(c for c in uploads(root) if c not in cases)
                        return self.send(200, json.dumps(preview))
                    if stream and stream[1].startswith("u") and stream[2] == "gemini":
                        return self.send(403)
                    if not 0 < size <= 8192:
                        return self.send(400)
                    body = self.rfile.read(size)
                    if enterprise:
                        if json.loads(body) != {}:
                            return self.send(400)
                        try:
                            advice = investigate_upload(root, enterprise[1], targets())
                        except (OSError, ValueError):
                            return self.send(409)
                        return self.send(200, json.dumps(advice))
                    if not stream or json.loads(body) != {}:
                        choice = Decision.model_validate_json(body)
                    if stream:
                        live = stream[2] == "gemini"
                        return self.stream(stream[1], live_root if live else root, choice, live)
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
