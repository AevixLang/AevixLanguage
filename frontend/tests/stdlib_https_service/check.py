"""Exercise a local maintained TLS server with a trusted Python client."""
from pathlib import Path
import http.client
import selectors
import socket
import ssl
import subprocess
import sys
import tempfile
import time


def check(program, openssl):
    with tempfile.TemporaryDirectory() as work:
        parent = Path(work)
        def run(*cmd):
            subprocess.run([openssl, *cmd], cwd=parent, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, timeout=15)

        (parent / "ca.cnf").write_text(
            "[req]\ndistinguished_name=dn\nx509_extensions=ca\n"
            "[dn]\n[ca]\nbasicConstraints=critical,CA:TRUE\n"
            "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
        )
        run("req", "-new", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
            "-config", "ca.cnf", "-subj", "/CN=Aevix local TLS CA",
            "-keyout", "ca.key", "-out", "ca.pem")
        run("req", "-new", "-nodes", "-newkey", "rsa:2048", "-subj", "/CN=localhost",
            "-keyout", "leaf.key", "-out", "leaf.csr")
        (parent / "leaf.ext").write_text(
            "basicConstraints=critical,CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\n"
            "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n"
            "subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n"
        )
        run("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
            "-CAcreateserial", "-out", "leaf.pem", "-days", "1", "-extfile", "leaf.ext")
        ctx = ssl.create_default_context(cafile=str(parent / "ca.pem"))
        ctx.verify_flags |= ssl.VERIFY_X509_STRICT
        with subprocess.Popen([program, parent / "leaf.pem", parent / "leaf.key"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    assert selector.select(3), "server did not print its port"
                    port = int(process.stdout.readline())
                payload = bytes(range(256)) * 30
                for request, body, expected in (("GET", None, b"hello"), ("POST", payload, payload), ("HEAD", None, b"")):
                    conn = http.client.HTTPSConnection("localhost", port, context=ctx, timeout=3)
                    try:
                        conn.request(request, "/echo", body=body)
                        resp = conn.getresponse()
                        assert resp.status == 200 and resp.read() == expected
                        assert resp.getheader("Connection") == "close"
                        assert resp.getheader("Content-Length") == str(5 if request in ("GET", "HEAD") else len(payload))
                    finally:
                        conn.close()
                stdout, stderr = process.communicate(timeout=3)
                assert process.returncode == 0 and not stderr, (process.returncode, stderr)
                assert stdout == b"HTTPS service passed three requests\n", stdout
                print(stdout.decode().strip())
            finally:
                if process.poll() is None:
                    process.kill()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), sys.argv[2])
