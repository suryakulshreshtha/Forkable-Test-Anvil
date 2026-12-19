"""A tiny shop website to practise on, with five bugs you can switch on.

Run it in its own terminal::

    python -m demo_target                # healthy site on http://127.0.0.1:8765
    python -m demo_target --bugs         # same site with 5 planted bugs
    python -m demo_target --port 9000    # use another port

Sign in with user ``demo_user`` and password ``demo-pass-123``.

Planted bugs (``--bugs``):
  B1  the home page throws a JavaScript error (console error)
  B2  the products page heading is misspelled "Prodcts"
  B3  a wrong password shows no error message
  B4  a 900 px banner makes the home page scroll sideways on phones
  B5  unknown pages answer 200 instead of 404 ("soft 404")
"""

from __future__ import annotations

import argparse
import html
import threading
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USERNAME = "demo_user"
PASSWORD = "demo-pass-123"
PRODUCTS = [
    ("Anvil Classic", "A dependable 50 kg forging anvil.", "199.00"),
    ("Hammer Pro", "Balanced 1.2 kg cross-peen hammer.", "39.50"),
    ("Tongs Set", "Three pairs of flat-jaw tongs.", "54.00"),
]

_STYLE = """
*{box-sizing:border-box}body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;color:#1d2433;background:#f6f7fb}
header{background:#1f3a5f;color:#fff;padding:12px 16px;display:flex;justify-content:space-between;align-items:center}
header a{color:#fff;margin-left:12px}main{max-width:720px;margin:0 auto;padding:16px}
form{display:grid;gap:10px;max-width:320px}label{font-weight:600}input{padding:8px;border:1px solid #9aa4b5;border-radius:6px;width:100%}
button{padding:10px;border:0;border-radius:6px;background:#2d6cdf;color:#fff;font-weight:600;cursor:pointer}
.alert{background:#fde8e8;color:#8a1c1c;padding:10px;border-radius:6px}.card{background:#fff;padding:12px;border-radius:8px;margin:8px 0}
.banner{width:900px;background:#ffe08a;padding:8px}
"""


def _page(title: str, body: str, *, bugs: bool, extra_head: str = "") -> bytes:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>{_STYLE}</style>{extra_head}</head>
<body><header><strong>Anvil Demo Shop</strong>
<nav aria-label="Main"><a href="/">Home</a><a href="/login">Sign in</a><a href="/products">Products</a></nav></header>
<main>{body}</main></body></html>""".encode()


class DemoHandler(BaseHTTPRequestHandler):
    bugs = False
    server_version = "AnvilDemo/1.0"

    def log_message(self, format, *args):  # keep the terminal quiet
        return

    # ----------------------------------------------------------------- helpers
    def _send(self, status: int, body: bytes, headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str, cookie: str | None = None) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _signed_in(self) -> bool:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return "demo_session" in cookie and cookie["demo_session"].value == "ok"

    # ------------------------------------------------------------------ routes
    def do_GET(self):  # noqa: N802 - name required by BaseHTTPRequestHandler
        path = urlparse(self.path).path
        if path == "/":
            return self._home()
        if path == "/login":
            return self._login_form()
        if path == "/products":
            return self._products()
        if path == "/logout":
            return self._redirect("/login", "demo_session=; Max-Age=0; Path=/")
        if path == "/health":
            return self._send(200, b"ok")
        return self._not_found()

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path != "/login":
            return self._not_found()
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        username = form.get("username", [""])[0]
        password = form.get("password", [""])[0]
        if username == USERNAME and password == PASSWORD:
            return self._redirect("/products", "demo_session=ok; Path=/; HttpOnly; SameSite=Lax")
        return self._login_form(error=True, username=username, status=401)

    def _home(self):
        banner = '<div class="banner">Free delivery on orders over 100!</div>' if self.bugs else ""
        script = "<script>window.addEventListener('load',()=>{undefinedFunction()})</script>" if self.bugs else ""
        body = f"""{banner}<h1>Welcome to the Anvil Demo Shop</h1>
<p>Tools for blacksmiths. <a href="/login">Sign in</a> to see products.</p>{script}"""
        self._send(200, _page("Anvil Demo Shop", body, bugs=self.bugs))

    def _login_form(self, error: bool = False, username: str = "", status: int = 200):
        alert = ""
        if error and not self.bugs:
            alert = '<div role="alert" class="alert">Username and password do not match.</div>'
        body = f"""<h1>Sign in</h1>{alert}
<form method="post" action="/login">
<label for="username">Username</label><input id="username" name="username" autocomplete="username" value="{html.escape(username)}">
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password">
<button type="submit">Sign in</button></form>"""
        self._send(status, _page("Sign in - Anvil Demo Shop", body, bugs=self.bugs))

    def _products(self):
        if not self._signed_in():
            return self._redirect("/login")
        heading = "Prodcts" if self.bugs else "Products"
        items = "".join(
            f'<li class="card"><h2>{html.escape(n)}</h2><p>{html.escape(d)}</p><p>£{p}</p></li>' for n, d, p in PRODUCTS
        )
        body = (
            f'<h1>{heading}</h1><ul aria-label="Product list" style="list-style:none;padding:0">{items}</ul>'
            '<p><a href="/logout">Sign out</a></p>'
        )
        self._send(200, _page("Products - Anvil Demo Shop", body, bugs=self.bugs))

    def _not_found(self):
        body = "<h1>Page not found</h1><p>Sorry, that page does not exist.</p>"
        self._send(200 if self.bugs else 404, _page("Not found - Anvil Demo Shop", body, bugs=self.bugs))


def make_server(host: str = "127.0.0.1", port: int = 8765, bugs: bool = False) -> ThreadingHTTPServer:
    handler = type("Handler", (DemoHandler,), {"bugs": bugs})
    return ThreadingHTTPServer((host, port), handler)


def serve_in_thread(port: int = 0, bugs: bool = False) -> tuple[ThreadingHTTPServer, str]:
    """Start the demo site in a background thread (used by the test suite)."""
    server = make_server(port=port, bugs=bugs)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, real_port = server.server_address[0], server.server_address[1]
    assert isinstance(host, str), "demo server always binds an IPv4/IPv6 host, never a bytes AF_UNIX address"
    return server, f"http://{host}:{real_port}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the Anvil demo shop for practice tests.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--bugs", action="store_true", help="switch on the 5 planted bugs")
    args = parser.parse_args(argv)
    server = make_server(args.host, args.port, args.bugs)
    mode = "WITH 5 planted bugs" if args.bugs else "healthy"
    print(f"Anvil demo shop ({mode}) on http://{args.host}:{args.port}  -  press Ctrl+C to stop")
    print(f"Sign in with {USERNAME} / {PASSWORD}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
