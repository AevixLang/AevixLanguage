"""Independent, loopback-only TLS/HTTP oracle for the bounded native ABI and Aevix API."""

from __future__ import annotations

import hashlib
import http.server
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

BINARY = b"A\x00\xff\x80\r\nZ"
LIMIT = 1048576


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def request(self):
        try:
            stated = self.headers.get("Content-Length")
            length = int(stated) if stated is not None else 0
            assert 0 <= length <= LIMIT
            body = self.rfile.read(length)
            assert len(body) == length
            assert self.headers.get("Transfer-Encoding") is None
            assert self.headers.get("Expect") is None
            with self.server.seen_lock:
                self.server.seen.append(
                    (self.command, self.path, stated, self.headers.get("Content-Type"), body)
                )
            status, reply = 200, BINARY
            if self.path == "/slow":
                time.sleep(0.35)
            elif self.path == "/post":
                status, reply = 201, body
            elif self.path == "/max":
                status, reply = 201, hashlib.sha256(body).hexdigest().encode("ascii")
            elif self.path == "/bad-status":
                status = 409
            elif self.path == "/redirect":
                status, reply = 307, b""
            elif self.path == "/cap":
                reply = b"abc" * 17
            elif self.path == "/chunked":
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(b"2\r\nab\r\n3\r\ncde\r\n0\r\n\r\n")
                return

            self.send_response(status)
            self.send_header("Content-Length", str(len(reply)))
            self.send_header("Connection", "close")
            if status == 307:
                self.send_header("Location", "/should-not-follow")
            if self.path == "/headers":
                self.send_header("X-Large", "x" * 17000)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(reply)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass

    do_GET = request
    do_HEAD = request
    do_POST = request


def check(probe, openssl):
    probe = Path(probe).resolve(strict=True)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ca, cert, key = root / "ca.pem", root / "leaf.pem", root / "leaf.key"

        def sslcmd(*cmd):
            subprocess.run(
                [openssl, *cmd], cwd=root, check=True, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, timeout=15
            )

        sslcmd("req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048",
               "-days", "1", "-subj", "/CN=Aevix isolated test CA",
               "-keyout", "ca.key", "-out", "ca.pem")
        sslcmd("req", "-new", "-nodes", "-newkey", "rsa:2048",
               "-subj", "/CN=localhost", "-keyout", "leaf.key", "-out", "leaf.csr")
        (root / "leaf.ext").write_text("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n")
        sslcmd("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
               "-CAcreateserial", "-out", "leaf.pem", "-days", "1", "-extfile", "leaf.ext")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(cert, key)

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.seen = []
            server.seen_lock = threading.Lock()
            server.socket = ctx.wrap_socket(server.socket, server_side=True)
            task = threading.Thread(target=server.serve_forever)
            task.start()
            port = server.server_address[1]

            def call(method, path, *, host="localhost", trusted=ca, ms=2000, cap=64,
                     body="empty", scheme="https"):
                address = f"{scheme}://{host}:{port}{path}"
                env = dict(os.environ)
                for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY",
                          "all_proxy", "ALL_PROXY"):
                    env[k] = "http://127.0.0.1:1"
                env["no_proxy"] = env["NO_PROXY"] = ""
                # Never turn off verification; trust only the fixture when asked.
                output = subprocess.run(
                    [probe, str(method), address, str(trusted), str(ms), str(cap), body],
                    env=env, cwd=root, capture_output=True, timeout=6, check=True
                )
                assert output.stderr == b"", output.stderr.decode(errors="replace")
                line, raw = output.stdout.split(b"\n", 1)
                code, status, count = map(int, line.split())
                assert count == len(raw)
                return (code, status, raw)

            try:
                assert call("legacy", "/legacy") == (0, 200, BINARY)
                assert call(0, "/get") == (0, 200, BINARY)
                assert call(1, "/head", cap=0) == (0, 200, b"")
                assert call(2, "/post", body="binary") == (0, 201, BINARY)
                assert call(2, "/post", cap=0) == (0, 201, b"")
                payload = bytes(range(251)) * (LIMIT // 251) + bytes(range(LIMIT % 251))
                digest = hashlib.sha256(payload).hexdigest().encode("ascii")
                assert call(2, "/max", body="max") == (0, 201, digest)
                assert call(2, "/bad-status", body="binary") == (0, 409, BINARY)
                assert call(2, "/redirect", body="binary") == (0, 307, b"")
                assert call(2, "/cap", body="binary", cap=16) == (5, 0, b"")
                assert call(2, "/chunked", body="binary", cap=4) == (5, 0, b"")
                assert call(1, "/headers", cap=0) == (5, 0, b"")
                assert call(2, "/slow", body="binary", ms=60) == (3, 0, b"")
                assert call(2, "/untrusted", trusted="", body="binary") == (4, 0, b"")
                assert call(2, "/wrong-host", host="127.0.0.1", body="binary") == (4, 0, b"")
                assert call(2, "/clear", scheme="http", body="binary") == (1, 0, b"")
                assert call(2, "/fragment#hidden", body="binary") == (1, 0, b"")
                assert call(2, "/over", body="over") == (1, 0, b"")
                assert call(1, "/head-with-body", body="binary") == (1, 0, b"")
                assert call(0, "/get-with-body", body="binary") == (1, 0, b"")
                assert call(88, "/bad-method") == (1, 0, b"")

                with server.seen_lock:
                    seen = server.seen.copy()
                assert ("HEAD", "/head", None, None, b"") in seen
                assert ("POST", "/post", "7", "application/octet-stream", BINARY) in seen
                assert ("POST", "/post", "0", "application/octet-stream", b"") in seen
                assert ("POST", "/max", str(LIMIT), "application/octet-stream", payload) in seen
                forbidden = {"/untrusted", "/wrong-host", "/clear", "/fragment",
                             "/should-not-follow", "/over", "/head-with-body",
                             "/get-with-body", "/bad-method"}
                assert not any(path in forbidden for _, path, _, _, _ in seen)
            finally:
                server.shutdown()
                task.join()


if __name__ == "__main__":
    openssl = sys.argv[2] if len(sys.argv) > 2 else shutil.which("openssl")
    if not openssl:
        raise SystemExit("OpenSSL command not found")
    check(sys.argv[1], openssl)
    print("PASS HTTPS GET/HEAD/POST: binary bodies, verified TLS, no redirect/proxy, caps, deadlines")
