"""Local-only HTTP interface to RSI Math Lab (Python standard library)."""
import argparse
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import threading
import webbrowser

from lab import Lab

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/ui.js": ("ui.js", "text/javascript"), "/logo.svg": ("logo.svg", "image/svg+xml")}


class LocalServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can bind two listeners to the same loopback port.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime="application/json", status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        host = f"{HOST}:{self.server.server_port}"
        return (self.headers.get("Host") == host and
                self.headers.get("Origin", "http://" + host) == "http://" + host and
                (self.path == "/" or
                 self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none")))

    def do_GET(self):
        if not self.valid():
            return self.reply({"error": "Local access only."}, status=403)
        if self.path in FILES:
            name, mime = FILES[self.path]
            asset = (STATIC / name).read_bytes()
            if name == "index.html":
                # The same shell runs independently from static hosting.
                asset = asset.replace(b'data-runtime="browser"', b'data-runtime="local"', 1)
            return self.reply(asset, mime)
        if self.path == "/api/state":
            return self.reply(self.server.lab.state())
        if self.path == "/api/job":
            return self.reply(self.server.lab.status())
        if self.path == "/api/health":
            return self.reply({"app": "rsi-math-lab"})
        self.reply({}, status=404)

    def do_POST(self):
        if not self.valid() or self.headers.get("X-RSI") != "1":
            return self.reply({"error": "Request not allowed."}, status=403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384 or self.headers.get_content_type() != "application/json":
                raise ValueError("Send a JSON request of up to 16 KiB.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Invalid format.")
            lab = self.server.lab
            if self.path == "/api/run":
                lab.start(data.get("expressions"), data.get("bound"), data.get("limit"))
            elif self.path == "/api/neural":
                return self.reply(lab.neural_action(data.get("action")))
            elif self.path == "/api/stop":
                lab.stop.set()
            elif self.path == "/api/close":
                if lab.status()["busy"]:
                    raise ValueError("Stop the investigation before closing the lab.")
                threading.Thread(target=self.server.shutdown).start()
            else:
                return self.reply({}, status=404)
            self.reply(lab.status())
        except (ValueError, RecursionError) as exc:
            self.reply({"error": str(exc)}, status=400)

    def log_message(self, *args):
        pass


def serve():
    parser = argparse.ArgumentParser(description="RSI Math Lab")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = f"http://{HOST}:{args.port}/"
    try:
        server = LocalServer((HOST, args.port), Handler)
    except OSError:
        conn = HTTPConnection(HOST, args.port, timeout=3)
        try:
            conn.request("GET", "/api/health")
            response = conn.getresponse()
            if response.status != 200 or json.loads(response.read(256)) != {"app": "rsi-math-lab"}:
                raise ValueError
        except (OSError, ValueError, HTTPException):
            raise SystemExit("Port in use. Run app.py --port 8766.")
        finally:
            conn.close()
        print(f"RSI Math Lab already running at {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return
    with server:
        server.lab = Lab()
        print(f"RSI Math Lab  |  {url}  |  Ctrl+C to close", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.lab.stop.set()


if __name__ == "__main__":
    serve()
