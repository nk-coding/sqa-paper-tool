"""In-process stand-ins for the notification servers: a minimal SMTP server on a socket (enough of RFC
5321 for ``smtplib``: EHLO, AUTH PLAIN, MAIL, RCPT, DATA, QUIT) and a Rocket.Chat REST server
(``im.create``, ``chat.postMessage``) on ``http.server``. Both record what they received."""

from __future__ import annotations

import base64
import json
import socket
import threading
from contextlib import contextmanager
from email import message_from_bytes
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeSmtp:
    def __init__(self) -> None:
        self.mails: list = []
        self.logins: list[tuple[str, str]] = []
        self.envelopes: list[tuple[str, list[str]]] = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn, conn.makefile("rb") as rfile:
                self._session(conn, rfile)

    def _session(self, conn, rfile) -> None:
        conn.sendall(b"220 fake ESMTP\r\n")
        sender, rcpts = "", []
        for raw in rfile:
            line = raw.decode().rstrip("\r\n")
            verb = line.split(" ", 1)[0].upper()
            if verb == "EHLO":
                conn.sendall(b"250-fake\r\n250 AUTH PLAIN\r\n")
            elif verb == "AUTH":
                _, user, password = base64.b64decode(line.split()[2]).split(b"\0")
                self.logins.append((user.decode(), password.decode()))
                conn.sendall(b"235 ok\r\n")
            elif verb == "MAIL":
                sender, rcpts = line.split(":", 1)[1].strip(" <>"), []
                conn.sendall(b"250 ok\r\n")
            elif verb == "RCPT":
                rcpts.append(line.split(":", 1)[1].strip(" <>"))
                conn.sendall(b"250 ok\r\n")
            elif verb == "DATA":
                conn.sendall(b"354 go\r\n")
                self._data(rfile)
                self.envelopes.append((sender, rcpts))
                conn.sendall(b"250 queued\r\n")
            elif verb == "QUIT":
                conn.sendall(b"221 bye\r\n")
                return
            else:
                conn.sendall(b"250 ok\r\n")

    def _data(self, rfile) -> None:
        lines = []
        for raw in rfile:
            if raw in (b".\r\n", b".\n"):
                break
            lines.append(raw[1:] if raw.startswith(b"..") else raw)
        self.mails.append(message_from_bytes(b"".join(lines), policy=default))


@contextmanager
def fake_smtp():
    server = FakeSmtp()
    server._thread.start()
    try:
        yield server
    finally:
        server.sock.close()


class FakeRocketChat:
    def __init__(self, fail: str | None = None) -> None:
        self.calls: list[tuple[str, dict, dict]] = []
        self.fail = fail
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - http.server's name
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
                outer.calls.append((self.path, dict(self.headers), body))
                if outer.fail and self.path.endswith(outer.fail):
                    status, answer = 400, {"success": False, "error": "error-invalid-user"}
                elif self.path == "/api/v1/im.create":
                    status, answer = 200, {"success": True, "room": {"rid": f"dm-{body.get('username')}"}}
                else:
                    status, answer = 200, {"success": True, "message": {"_id": "m1"}}
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"


@contextmanager
def fake_rocketchat(fail: str | None = None):
    rc = FakeRocketChat(fail)
    thread = threading.Thread(target=rc.server.serve_forever, daemon=True)
    thread.start()
    try:
        yield rc
    finally:
        rc.server.shutdown()
        rc.server.server_close()
