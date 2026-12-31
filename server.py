# Serves the two pages, their JSON APIs and the Claude app's connector on port 8060. Trusts the OIDC_CLAIM_ headers, so only the gateway may reach it.
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mcp, training, videos
from common import Reply, Request

WWW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "www")
PAGES = ("/training.html", "/videos.html")
APIS = {"/training": training.handle, "/videos": videos.handle, "/mcp": mcp.handle}

class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body=b"", **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def page(self, path):
        with open(WWW + path, "rb") as f:
            self.answer(200, f.read(), Content_Type="text/html; charset=utf-8", Cache_Control="no-cache")

    def do_GET(self):
        request = Request(self)
        if request.path == "/mcp" and request.method == "GET" and "text/html" in self.headers.get("Accept", ""):
            self.page("/connect.html")      # a person's browser: how to connect Claude, without a login
        elif request.path in APIS:
            try:
                APIS[request.path](request)
            except Reply as r:
                status, body = r.args
                code = int(status.split()[0])
                if body is None:
                    self.answer(code)
                else:
                    self.answer(code, (json.dumps(body, ensure_ascii=False) + "\n").encode(),
                                Content_Type="application/json", Cache_Control="no-store")
        elif request.path in PAGES and request.method == "GET":
            self.page(request.path)
        elif request.path == "/" and request.method == "GET":
            self.answer(302, Location="/training.html")
        else:
            self.send_error(404)

    do_POST = do_GET

    def log_request(self, code="-", size="-"):
        pass        # the gateway's access log has every request

ThreadingHTTPServer(("", 8060), Handler).serve_forever()
