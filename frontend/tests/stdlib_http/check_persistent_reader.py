"""Verify retained requests and terminal states using real loopback TCP."""
import selectors
import socket
import subprocess


def _get(path, *, close=False):
    option = b"Connection: close\r\n" if close else b""
    return b"GET " + path + b" HTTP/1.1\r\nHost: local\r\n" + option + b"\r\n"


def _post(path, size):
    return b"POST " + path + b" HTTP/1.1\r\nHost: local\r\nContent-Length: " + str(size).encode() + b"\r\n\r\n"


def _one(program, scenario, chunks, output, *, half_close=False):
    with subprocess.Popen([program, scenario], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                assert selector.select(5), "listener did not start"
                port = int(proc.stdout.readline())
                assert proc.stdout.readline() == b"ready\n"
            with socket.create_connection(("127.0.0.1", port), timeout=5) as peer:
                for data in chunks:
                    peer.sendall(data)
                if half_close:
                    peer.shutdown(socket.SHUT_WR)
                got, err = proc.communicate(timeout=6)
                assert (proc.returncode, got, err) == (0, output, b""), scenario
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            proc.communicate()
            raise


def check(program):
    body = bytes(range(256)) * 30
    header = _post(b"/body", len(body))
    pair = header + body + _get(b"/tail", close=True)
    _one(program, "pair", [pair[:19], pair[19:]],
         b"/body 7680 979200 true\n/tail 0 0 false\nclosed\nclosed\n")
    _one(program, "cap", [_get(b"/one") + _get(b"/two") + _get(b"/never")],
         b"/one 0 0 true\n/two 0 0 false\nrequest-limit\nrequest-limit\n")
    _one(program, "protocol", [_get(b"/close", close=True) + _get(b"/never")],
         b"/close 0 0 false\nclosed\nclosed\n")
    _one(program, "empty", [], b"end\nend\n", half_close=True)
    _one(program, "between", [_get(b"/one")], b"/one 0 0 true\nend\nend\n", half_close=True)
    _one(program, "partial-head", [b"GET / HTTP/1.1\r\n"],
         b"truncated\nclosed\n", half_close=True)
    _one(program, "short", [_post(b"/", 3) + b"x"], b"truncated\nclosed\n", half_close=True)
    _one(program, "invalid", [b"GET / HTTP/1.1\r\nHost: host\r\nConnection: ,close\r\n\r\n"],
         b"invalid-head\nclosed\n")
    oversized = b"GET / HTTP/1.1\r\nHost: local\r\nX: "
    oversized += b"a" * (16384 - len(oversized))
    _one(program, "head-limit", [oversized],
         b"head-limit\nclosed\n")
    _one(program, "body-limit", [_post(b"/", 8193) + _get(b"/never")],
         b"body-limit\nclosed\n")
    _one(program, "idle", [], b"idle-timeout\nclosed\n")
    _one(program, "stall", [_post(b"/", 9) + b"x"], b"request-timeout\nclosed\n")
