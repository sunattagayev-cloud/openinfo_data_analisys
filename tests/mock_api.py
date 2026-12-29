"""openinfo.uz API'ning mahalliy nusxasi: internetsiz sinash uchun.

    python -m tests.mock_api 8901
    OPENINFO_BASE_URL=http://127.0.0.1:8901/reports streamlit run app.py
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .samples import database, list_row

DATA = database()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        parts = url.path.strip("/").split("/")[1:]
        reports = DATA.get("/".join(parts[:2]))
        if reports is None:
            return self._send(404, {"detail": "Not found."})
        if len(parts) == 3:
            found = next((r for r in reports if str(r["id"]) == parts[2]), None)
            return self._send(200, found) if found else self._send(404, {"detail": "Not found."})
        search = parse_qs(url.query).get("search", [""])[0].lower()
        rows = [r for r in map(list_row, reports)
                if search in f"{r['organization_name']} {r['organization_inn']} {r['organization_ticket_name']}".lower()]
        return self._send(200, {"count": len(rows), "total_pages": 1, "next": None, "results": rows})

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:
        pass


def serve(port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8901).serve_forever()
