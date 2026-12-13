"""Ephemeral HTTPS server: certificate identity, body cap, redirect, deadline."""
import http.server
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import time


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == "/slow":
            time.sleep(0.35)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "https://127.0.0.1:1/")
            payload = b""
        else:
            self.send_response(200)
            payload = b"A\x00\xffz"
        self.send_header("Content-Length", str(len(payload)))
        try:
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, OSError):
            pass


def check(probe, openssl):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ca, cert, key = root / "ca.pem", root / "leaf.pem", root / "leaf.key"
        def sslcmd(*cmd):
            subprocess.run([openssl, *cmd], cwd=root, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, timeout=15)
        sslcmd("req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048",
               "-days", "1", "-subj", "/CN=Aevix ephemeral test CA", "-keyout", "ca.key", "-out", "ca.pem")
        sslcmd("req", "-new", "-nodes", "-newkey", "rsa:2048", "-subj", "/CN=localhost",
               "-keyout", "leaf.key", "-out", "leaf.csr")
        (root / "leaf.ext").write_text("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n")
        sslcmd("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
               "-CAcreateserial", "-out", "leaf.pem", "-days", "1", "-extfile", "leaf.ext")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            task = threading.Thread(target=server.serve_forever)
            task.start()
            port = server.server_address[1]
            def get(host, path, ca ="", ms=2000, cap=64):
                address = f"https://{host}:{port}{path}"
                env = dict(os.environ, HTTPS_PROXY="http://127.0.0.1:1", NO_PROXY="")
                out = subprocess.check_output([probe, address, ca, str(ms), str(cap)], env=env, timeout=5)
                line, body = out.split(b"\n", 1)
                return (tuple(map(int, line.split())), body)
            try:
                assert get("localhost", "/", ca) == ((0, 200, 4), b"A\x00\xffz")
                assert get("127.0.0.1", "/", ca)[0][0] == 4, "name mismatch must be refused"
                assert get("localhost", "/")[0][0] == 4, "untrusted CA must be refused"
                assert get("localhost", "/", ca, cap=3)[0][0] == 5, "overflow must not return partial body"
                assert get("localhost", "/redirect", ca) == ((0, 302, 0), b""), "redirect was followed"
                assert get("localhost", "/slow", ca, ms=50)[0][0] == 3, "deadline did not expire"
            finally:
                server.shutdown()
                task.join()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), sys.argv[2])
    print("PASS HTTPS verified CA and hostname, caps, redirect policy and timeout")
