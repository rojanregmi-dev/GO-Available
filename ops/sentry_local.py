"""Local Sentry envelope ingest for development checks. Not a hosted Sentry project."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import gzip
import json
import os
import sys

STORE = Path(os.getenv("GOA_SENTRY_STORE", "/tmp/goa-sentry-events.jsonl"))
HOST = os.getenv("GOA_SENTRY_HOST", "127.0.0.1")
PORT = int(os.getenv("GOA_SENTRY_PORT", "9000"))


def parse_envelope(raw):
    events = []
    pos = 0

    def read_line():
        nonlocal pos
        newline = raw.find(b"\n", pos)
        if newline < 0:
            line = raw[pos:]
            pos = len(raw)
            return line
        line = raw[pos:newline]
        pos = newline + 1
        return line

    if raw:
        read_line()
    while pos < len(raw):
        header = read_line().strip()
        if not header:
            continue
        meta = json.loads(header)
        length = meta.get("length")
        if length is None:
            payload = read_line()
        else:
            payload = raw[pos : pos + int(length)]
            pos += int(length)
            if pos < len(raw) and raw[pos : pos + 1] == b"\n":
                pos += 1
        if meta.get("type") in {None, "event"}:
            events.append(json.loads(payload))
    return events


class Ingest(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if self.path != "/events":
            self.send_error(404)
            return
        body = STORE.read_bytes() if STORE.exists() else b""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            encoding = self.headers.get("Content-Encoding", "")
            if encoding == "gzip" or raw.startswith(b"\x1f\x8b"):
                raw = gzip.decompress(raw)
            if self.path.endswith("/store/"):
                events = [json.loads(raw)]
            else:
                events = parse_envelope(raw)
        except (OSError, ValueError, json.JSONDecodeError):
            self.send_error(400)
            return
        STORE.parent.mkdir(parents=True, exist_ok=True)
        with STORE.open("a") as handle:
            for event in events:
                handle.write(json.dumps(event) + "\n")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"id":"local"}')

    def log_message(self, *args):
        pass


def main():
    if "--reset" in sys.argv and STORE.exists():
        STORE.unlink()
    server = ThreadingHTTPServer((HOST, PORT), Ingest)
    print(f"READY http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
