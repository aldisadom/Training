# What the server hands to videos.py, training.py and mcp.py, and how they answer.
import json, urllib.parse

class Reply(Exception):
    """The answer to a request: ends its handling wherever it is raised."""

def reply(status, body):
    raise Reply(status, body)

class Request:
    def __init__(self, handler):
        url = urllib.parse.urlsplit(handler.path)
        self.method, self.path = handler.command, url.path
        self.query = urllib.parse.parse_qs(url.query)
        self.headers, self.rfile = handler.headers, handler.rfile

    def claim(self, name):
        # What the login says about the person, in headers that the gateway sets (README). http.server reads headers
        # as Latin-1, the gateway sends UTF-8
        return self.headers.get("OIDC_CLAIM_" + name, "").encode("latin-1").decode()

    def change(self, limit):
        # Only from the page's own script (or curl with the header): another site can't send a custom header
        # without CORS approval
        if self.headers.get("X-Requested-With") != "fetch":
            reply("403 Forbidden", {"error": "X-Requested-With: fetch missing"})
        return self.body(limit)

    def body(self, limit):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(length, limit)) or "{}")
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            reply("400 Bad Request", {"error": "body must be a JSON object"})
        return body
