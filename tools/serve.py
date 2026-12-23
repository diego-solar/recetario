"""Serves a folder on localhost for tests and screenshots, without caching."""

import functools
import http.server
import sys
import threading
from contextlib import contextmanager


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


Quiet.extensions_map |= {".js": "text/javascript", ".webmanifest": "application/manifest+json"}


@contextmanager
def serving(folder, port: int = 0):
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", port), functools.partial(Quiet, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()


if __name__ == "__main__":
    with serving(sys.argv[1], int(sys.argv[2])) as url:
        print(url)
        threading.Event().wait()
