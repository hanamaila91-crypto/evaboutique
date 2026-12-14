#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small static preview server with a friendly 404 page. No dependencies."""

from __future__ import annotations

import argparse
import http.server
import os
import sys
from functools import partial
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if code == 404:
            page = BASE / "404.html"
            if page.exists():
                body = page.read_bytes()
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
                return
        super().send_error(code, message, explain)

    def log_message(self, fmt: str, *args: object) -> None:
        print("  " + (fmt % args))


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview the EVA Boutique static site.")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument("--bind", default="127.0.0.1")
    args = parser.parse_args()

    handler = partial(Handler, directory=str(BASE))
    with http.server.ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f"EVA Boutique preview: http://{args.bind}:{args.port}/")
        print("اضغطي Ctrl+C للإيقاف.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nتم إيقاف السيرفر.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
