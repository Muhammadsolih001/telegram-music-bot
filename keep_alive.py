import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Bot is running 24/7!")

    def log_message(self, format, *args):
        pass


def _run_http_server():
    port = int(os.getenv("PORT", "10000"))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


def _self_ping_loop():
    time.sleep(15)
    while True:
        external_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
        if external_url:
            try:
                urllib.request.urlopen(external_url, timeout=10)
            except Exception:
                pass
        time.sleep(300)  # Har 5 daqiqada o'zini uyg'otib turadi


def start_24_7():
    threading.Thread(target=_run_http_server, daemon=True).start()
    threading.Thread(target=_self_ping_loop, daemon=True).start()
