"""Run the bounded Aevix reactor against ordinary loopback HTTP clients."""
from contextlib import ExitStack
import os
from pathlib import Path
import selectors
import shutil
import socket
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


def request(method, path, length=None, close=False):
    headers = [f"{method} {path} HTTP/1.1", "Host: localhost"]
    if length is not None:
        headers.append(f"Content-Length: {length}")
    if close:
        headers.append("Connection: close")
    return ("\r\n".join(headers) + "\r\n\r\n").encode("ascii")


def response(stream, code, body, *, head=False, close=False):
    line = stream.readline(2048)
    assert line.startswith(f"HTTP/1.1 {code} ".encode("ascii")), line
    headers = {}
    while True:
        line = stream.readline(2048)
        if line == b"\r\n":
            break
        assert line.endswith(b"\r\n") and b": " in line, line
        name, value = line[:-2].split(b": ", 1)
        headers[name.lower()] = value
    assert headers[b"connection"] == (b"close" if close else b"keep-alive")
    assert int(headers[b"content-length"]) == len(body)
    if not head:
        assert stream.read(len(body)) == body


@pytest.mark.parametrize("flags", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_loopback_reactor(tmp_path, flags):
    shutil.copyfile(ROOT / "examples" / "http-reactor" / "main.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    executable = tmp_path / "reactor"
    toolchain = Path(os.environ.get("AEVIX_REACTOR_TEST_ROOT", ROOT))
    build = subprocess.run(
        [CLI, "-root", toolchain, "build", *flags, "-o", executable],
        cwd=tmp_path, env=dict(os.environ, AEVIX_OBJECT_CACHE="0"),
        capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    server = subprocess.Popen([executable], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp_path)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(server.stdout, selectors.EVENT_READ)
            assert selector.select(5), "no bound loopback port"
        port = int(server.stdout.readline())
        with ExitStack() as stack:
            def connect():
                sock = stack.enter_context(socket.create_connection(("127.0.0.1", port), timeout=2))
                stream = stack.enter_context(sock.makefile("rb"))
                return sock, stream

            slow, read_slow = connect()
            slow.sendall(request("POST", "/echo", 6) + b"A")
            fast, read_fast = connect()
            fast.sendall(request("GET", "/health"))
            # B must complete before we give A even one more byte.
            response(read_fast, 200, b"ok\n")
            slow.sendall(b"\x00\xffxyz")
            response(read_slow, 200, b"A\x00\xffxyz")

            fast.sendall(request("HEAD", "/health") + request("GET", "/health", close=True))
            response(read_fast, 200, b"ok\n", head=True)
            response(read_fast, 200, b"ok\n", close=True)
            assert read_fast.read(1) == b""

            echo, read_echo = connect()
            payload = bytes(range(256)) * 16
            echo.sendall(request("POST", "/echo", len(payload), close=True) + payload)
            response(read_echo, 200, payload, close=True)
            assert read_echo.read(1) == b""

            oversized, read_oversized = connect()
            oversized.sendall(request("POST", "/echo", 4097))
            response(read_oversized, 413, b"body limit\n", close=True)
            assert read_oversized.read(1) == b""

            truncated, read_truncated = connect()
            truncated.sendall(request("POST", "/echo", 5) + b"x")
            truncated.shutdown(socket.SHUT_WR)
            response(read_truncated, 400, b"bad request\n", close=True)
            assert read_truncated.read(1) == b""

            capped, read_capped = connect()
            capped.sendall(request("GET", "/health") * 9)
            for i in range(8):
                response(read_capped, 200, b"ok\n", close=i == 7)
            assert read_capped.read(1) == b""

            if flags == ["--mode", "debug"]:
                # Bytes received inside a request do not reset its deadline.
                drip, read_drip = connect()
                drip.settimeout(4)
                started = time.monotonic()
                drip.sendall(request("POST", "/echo", 3) + b"x")
                time.sleep(2)
                drip.sendall(b"y")
                assert read_drip.read(1) == b""
                assert time.monotonic() - started < 6
                slow.close()
                slow, read_slow = connect()
                slow.sendall(request("GET", "/health"))
                response(read_slow, 200, b"ok\n")

            stopping, read_stopping = connect()
            stopping.sendall(request("POST", "/stop", 0))
            response(read_stopping, 200, b"stopping\n", close=True)
            assert read_stopping.read(1) == b""
            assert read_slow.read(1) == b"", "idle peer must not delay shutdown"
            assert server.wait(timeout=3) == 0
            assert server.stderr.read() == b""
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
        server.stdout.close()
        server.stderr.close()
