from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

CURRENT_PLAYER_FILE = Path(__file__).parent / "current_player.json"

class BridgeHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/player":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body)
                name = str(data.get("name", "")).strip()
                if name:
                    CURRENT_PLAYER_FILE.write_text(json.dumps({"name": name}), encoding="utf-8")
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        return  # keep console clean

if __name__ == "__main__":
    print("Bridge listening on http://127.0.0.1:8765 ...")
    HTTPServer(("127.0.0.1", 8765), BridgeHandler).serve_forever()