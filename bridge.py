from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import time

BASE_DIR = Path(__file__).parent
CURRENT_PLAYER_FILE = BASE_DIR / "current_player.json"
SALES_QUEUE_FILE = BASE_DIR / "sales_queue.json"


def append_sale(entry: dict):
    events = []
    if SALES_QUEUE_FILE.exists():
        try:
            events = json.loads(SALES_QUEUE_FILE.read_text(encoding="utf-8"))
        except Exception:
            events = []
    entry["ts"] = time.time()
    events.append(entry)
    # Atomic write
    tmp = SALES_QUEUE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(events, indent=2), encoding="utf-8")
    tmp.replace(SALES_QUEUE_FILE)


class BridgeHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body)
        except Exception:
            data = {}

        if self.path == "/player":
            name = str(data.get("name", "")).strip()
            if name:
                CURRENT_PLAYER_FILE.write_text(json.dumps({"name": name}), encoding="utf-8")
            self._ok()
        elif self.path == "/sale":
            name = str(data.get("name", "")).strip()
            if name:
                append_sale({
                    "name": name,
                    "price": float(data.get("price", 0.0)),
                    "winner": str(data.get("winner", "")).strip(),
                    "status": str(data.get("status", "SOLD")).upper(),
                })
            self._ok()
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _ok(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    print("Bridge listening on http://127.0.0.1:8765 (/player, /sale) ...")
    HTTPServer(("127.0.0.1", 8765), BridgeHandler).serve_forever()