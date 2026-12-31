"""Local Alertmanager webhook receiver. Records delivered alerts as JSON lines."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import sys

STORE = Path(os.getenv("GOA_ALERT_STORE", "/tmp/goa-alerts.jsonl"))
HOST = os.getenv("GOA_ALERT_HOST", "0.0.0.0")
PORT = int(os.getenv("GOA_ALERT_PORT", "9099"))


class Receiver(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if self.path != "/alerts":
            self.send_error(404)
            return
        body = STORE.read_bytes() if STORE.exists() else b""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        STORE.parent.mkdir(parents=True, exist_ok=True)
        with STORE.open("a") as handle:
            handle.write(json.dumps(payload) + "\n")
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    if "--reset" in sys.argv and STORE.exists():
        STORE.unlink()
    server = ThreadingHTTPServer((HOST, PORT), Receiver)
    print(f"READY http://127.0.0.1:{PORT}/alerts", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
