"""Stillscore Studio: a small local web app on top of the renderer.

Uses only the Python standard library. It listens on 127.0.0.1 by default,
so nothing leaves your computer.
"""

from __future__ import annotations

import json
import mimetypes
import threading
import traceback
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .score import ScoreError, parse
from .sounds import BEDS, SR

WEB = Path(__file__).parent / "web"
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class Studio:
    def __init__(self, packs: Path, engine_name: str):
        self.packs = packs.resolve()
        self.packs.mkdir(parents=True, exist_ok=True)
        self.engine_name = engine_name
        self._engine = None
        self.jobs: dict[str, dict] = {}
        self.render_lock = threading.Lock()

    def engine(self):
        if self._engine is None:
            from .voices import get_engine

            self._engine = get_engine(self.engine_name)
        return self._engine

    def examples(self) -> list[dict]:
        from .cli import TEMPLATES

        out = []
        if EXAMPLES.is_dir():
            for p in sorted(EXAMPLES.glob("*.still")):
                out.append({"name": p.stem.replace("-", " ").title(), "text": p.read_text(encoding="utf-8")})
        if not out:
            out = [{"name": k.title(), "text": v} for k, v in TEMPLATES.items()]
        return out

    def check(self, text: str) -> dict:
        from .timeline import build
        from .voices import PreviewEngine

        score = parse(text)
        tl = build(score, PreviewEngine())
        return {
            "title": score.title,
            "kind": score.meta["kind"],
            "bed": score.meta["bed"],
            "duration_s": round(tl.seconds, 1),
            "estimated": True,
            "chapters": [{"title": c.title, "start_s": c.start / SR} for c in tl.chapters],
            "events": [{"type": e.type, "start_s": e.start / SR, "end_s": e.end / SR, **e.data} for e in tl.events],
            "warnings": tl.warnings,
        }

    def start_render(self, text: str) -> str:
        score = parse(text)  # fail fast on score problems
        job_id = uuid.uuid4().hex[:12]
        job = {"id": job_id, "state": "queued", "stage": "", "frac": 0.0, "detail": ""}
        self.jobs[job_id] = job

        def run():
            from .pack import render_pack

            with self.render_lock:
                job["state"] = "running"
                try:
                    def prog(stage, frac, detail=""):
                        job.update(stage=stage, frac=frac, detail=detail)

                    root, manifest, _ = render_pack(score, self.engine(), self.packs, zip_pack=True, progress=prog)
                    job.update(state="done", pack=root.name, manifest=manifest)
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    job.update(state="error", error=str(e))

        threading.Thread(target=run, daemon=True).start()
        return job_id


def make_handler(studio: Studio):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Stillscore"

        def log_message(self, fmt, *args):  # quieter console
            if "/api/jobs/" not in (args[0] if args else ""):
                super().log_message(fmt, *args)

        def _json(self, obj, status=200):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _file(self, path: Path):
            if not path.is_file():
                return self._json({"error": "not found"}, 404)
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if path.suffix == ".vtt":
                ctype = "text/vtt"
            if path.suffix == ".still":
                ctype = "text/plain; charset=utf-8"
            data = path.read_bytes()
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):  # lets the audio player seek
                a, _, b = rng[6:].partition("-")
                start = int(a or 0)
                end = int(b) if b else len(data) - 1
                end = min(end, len(data) - 1)
                chunk = data[start:end + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            else:
                chunk = data
                self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(chunk)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 2_000_000:
                raise ValueError("score is too large")
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path in ("/", "/index.html"):
                return self._file(WEB / "index.html")
            if path == "/api/examples":
                return self._json(studio.examples())
            if path == "/api/info":
                return self._json({"engine": studio.engine_name, "beds": BEDS})
            if path.startswith("/api/jobs/"):
                job = studio.jobs.get(path.rsplit("/", 1)[-1])
                return self._json(job or {"error": "no such job"}, 200 if job else 404)
            if path.startswith("/packs/"):
                target = (studio.packs / path[len("/packs/"):]).resolve()
                if studio.packs not in target.parents:
                    return self._json({"error": "not found"}, 404)
                return self._file(target)
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._body()
                text = str(body.get("text", ""))
                if path == "/api/check":
                    return self._json(studio.check(text))
                if path == "/api/render":
                    return self._json({"job": studio.start_render(text)})
            except ScoreError as e:
                return self._json({"error": str(e), "line": e.line}, 400)
            except Exception as e:  # noqa: BLE001
                return self._json({"error": str(e)}, 400)
            return self._json({"error": "not found"}, 404)

    return Handler


def serve(host: str, port: int, packs: Path, engine: str = "kokoro", open_browser: bool = True) -> None:
    studio = Studio(packs, engine)
    httpd = ThreadingHTTPServer((host, port), make_handler(studio))
    url = f"http://{host}:{port}/"
    print(f"  Stillscore Studio is running at {url}  (Ctrl+C to stop)")
    print(f"  Packs are saved in {studio.packs}")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  stopped")
