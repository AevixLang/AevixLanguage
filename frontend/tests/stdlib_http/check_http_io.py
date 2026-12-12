"""Controlled local HTTP clients verify an Aevix one-request TCP server."""
import http.client
from pathlib import Path
import selectors
import socket
import subprocess
import sys


def exchange(port, chunks, *, half_close=False):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        for chunk in chunks:
            sock.sendall(chunk)
        if half_close:
            sock.shutdown(socket.SHUT_WR)
        data = bytearray()
        while True:
            new = sock.recv(16384)
            if not new:
                break
            data += new
            assert len(data) < 32768
    head, body = bytes(data).split(b"\r\n\r\n", 1)
    return head, body


def check(program):
    with subprocess.Popen([program], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                assert selector.select(3), "server did not print a port"
                port = int(proc.stdout.readline())
                assert proc.stdout.readline() == b"ready\n"
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", "/")
                r = client.getresponse()
                assert r.status == 200 and r.read() == b"hello"
                assert r.getheader("Connection") == "close"
                assert r.getheader("Content-Length") == "5"
            finally:
                client.close()
            head, body = exchange(port, [b"HEAD / HTTP/1.1\r\nHost: local\r\n\r\n"])
            assert head.startswith(b"HTTP/1.1 200 ") and b"Content-Length: 5" in head and not body
            payload = bytes(range(256)) * 30
            header = f"POST / HTTP/1.1\r\nHost: local\r\nContent-Length: {len(payload)}\r\n\r\n".encode()
            head, body = exchange(port, [header[:20], header[20:] + payload[:14], payload[14:]])
            assert head.startswith(b"HTTP/1.1 200 ") and body == payload
            head, body = exchange(port, [b"POST / HTTP/1.1\r\nHost: local\r\nContent-Length: 1\r\nContent-Length: 1\r\n\r\n"])
            assert head.startswith(b"HTTP/1.1 400 ") and body == b"invalid header"
            head, body = exchange(port, [b"POST / HTTP/1.1\r\nHost: local\r\nContent-Length: 3\r\n\r\nx"], half_close=True)
            assert head.startswith(b"HTTP/1.1 400 ") and body == b"truncated"
            head, body = exchange(port, [b"GET / HTTP/1.1\r\n"])
            assert head.startswith(b"HTTP/1.1 408 ") and not body
            stdout, stderr = proc.communicate(timeout=3)
            assert (proc.returncode, stdout, stderr) == (0, b"", b"")
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            print("server state", proc.communicate(), proc.returncode, file=sys.stderr)
            raise
        finally:
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
    print("PASS six local HTTP exchanges")
