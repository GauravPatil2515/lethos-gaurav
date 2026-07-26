#!/usr/bin/env python3
"""
serve.py — Tiny static file server for the GCS frontend.

Serves static/index.html at / and all /static/* assets from the project root.
Run from repo root:  python serve.py
"""
from http.server import HTTPServer, SimpleHTTPRequestHandler
import pathlib, sys

ROOT = pathlib.Path(__file__).parent.resolve()

class GCSHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # Serve files relative to project root so /static/js/app.js resolves
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        # Redirect bare / to the actual HTML page
        if self.path in ('/', ''):
            self.path = '/static/index.html'
        super().do_GET()

    def log_message(self, fmt, *args):
        # Quiet down the noise — only log errors
        if len(args) < 2 or args[1] not in ('200', '304'):
            super().log_message(fmt, *args)

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
print(f"GCS static server → http://0.0.0.0:{port}/  (serving from {ROOT})")
HTTPServer(('0.0.0.0', port), GCSHandler).serve_forever()
