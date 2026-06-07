from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ajae.sources import HTTPJobSource, LocalJSONJobSource, RobotsPolicy


def test_local_json_source_loads_jobs(tmp_path) -> None:
    path = tmp_path / "jobs.json"
    path.write_text(
        json.dumps({"jobs": [{"id": "one", "title": "Engineer", "company": "Acme"}]}),
        encoding="utf-8",
    )

    jobs = LocalJSONJobSource(path).discover()

    assert len(jobs) == 1
    assert jobs[0].id == "one"


def test_http_source_respects_robots_txt() -> None:
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            hits.append(self.path)
            if self.path == "/robots.txt":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"User-agent: *\nAllow: /allowed\nDisallow: /blocked\n")
                return
            if self.path == "/allowed/jobs.json":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {
                            "jobs": [
                                {
                                    "id": "allowed",
                                    "title": "Allowed Engineer",
                                    "company": "Robots Co",
                                    "description": "Python",
                                }
                            ]
                        }
                    ).encode("utf-8")
                )
                return
            if self.path == "/blocked/jobs.json":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"jobs": [{"id": "blocked"}]}')
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        source = HTTPJobSource(
            [f"{base}/allowed/jobs.json", f"{base}/blocked/jobs.json"],
            robots_policy=RobotsPolicy(timeout=2),
        )

        jobs = source.discover()

        assert [job.id for job in jobs] == ["allowed"]
        assert "/allowed/jobs.json" in hits
        assert "/blocked/jobs.json" not in hits
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_http_source_does_not_follow_redirect_to_disallowed_path() -> None:
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            hits.append(self.path)
            if self.path == "/robots.txt":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"User-agent: *\nAllow: /allowed\nDisallow: /blocked\n")
                return
            if self.path == "/allowed/redirect":
                self.send_response(302)
                self.send_header("Location", "/blocked/jobs.json")
                self.end_headers()
                return
            if self.path == "/blocked/jobs.json":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {
                            "jobs": [
                                {
                                    "id": "blocked",
                                    "title": "Blocked Engineer",
                                    "company": "Robots Co",
                                }
                            ]
                        }
                    ).encode("utf-8")
                )
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        source = HTTPJobSource(
            [f"{base}/allowed/redirect"],
            robots_policy=RobotsPolicy(timeout=2),
        )

        assert source.discover() == []
        assert "/allowed/redirect" in hits
        assert "/blocked/jobs.json" not in hits
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_missing_robots_is_not_fetched_by_default() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/robots.txt":
                self.send_response(404)
                self.end_headers()
                return
            raise AssertionError("job URL should not be fetched without robots.txt")

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        source = HTTPJobSource([f"{base}/jobs.json"], robots_policy=RobotsPolicy(timeout=2))

        assert source.discover() == []
    finally:
        server.shutdown()
        thread.join(timeout=2)
