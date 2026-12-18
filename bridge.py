from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import threading
import time
from ai_lookup import lookup_and_cache_player, player_exists_in_csv

BASE_DIR = Path(__file__).parent
CURRENT_PLAYER_FILE = BASE_DIR / "current_player.json"
SALES_QUEUE_FILE = BASE_DIR / "sales_queue.json"
_in_flight = set()
_flight_lock = threading.Lock()


def append_sale(entry: dict):
    events = []
    if SALES_QUEUE_FILE.exists():
        try:
            events = json.loads(SALES_QUEUE_FILE.read_text(encoding="utf-8"))
        except Exception:
            events = []
    entry["ts"] = time.time()
    events.append(entry)
    tmp = SALES_QUEUE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(events, indent=2), encoding="utf-8")
    tmp.replace(SALES_QUEUE_FILE)


def trigger_ai_lookup(name: str, card_role: str = "", card_is_os: int = 0, base_price: float = 0.30):
    key = name.strip().lower()
    if not key or player_exists_in_csv(name):
        return
    with _flight_lock:
        if key in _in_flight:
            return
        _in_flight.add(key)

    def worker():
        try:
            lookup_and_cache_player(name, card_role, card_is_os, base_price)
        finally:
            with _flight_lock:
                _in_flight.discard(key)

    threading.Thread(target=worker, daemon=True).start()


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
                trigger_ai_lookup(
                    name=name,
                    card_role=str(data.get("role", "")).strip(),
                    card_is_os=int(data.get("is_os", 0) or 0),
                    base_price=float(data.get("base_price", 0.30) or 0.30),
                )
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
    print("Bridge listening on http://127.0.0.1:8765 (/player, /sale + AI auto-lookup) ...")
    HTTPServer(("127.0.0.1", 8765), BridgeHandler).serve_forever()
