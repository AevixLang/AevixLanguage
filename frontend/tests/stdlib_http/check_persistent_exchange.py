"""Check exact request/response boundaries on a single TCP connection."""
import selectors
import socket
import struct
import subprocess


def _request(method, target, *, version=b"1.1", option=b"", body=b""):
    request = method + b" " + target + b" HTTP/" + version + b"\r\nHost: local\r\n"
    if option:
        request += b"Connection: " + option + b"\r\n"
    if body:
        request += b"Content-Length: " + str(len(body)).encode() + b"\r\n"
    return request + b"\r\n" + body


def _response(status, *, version=b"1.1", close=False, body=b"data", head=False):
    result = b"HTTP/" + version + b" " + str(status).encode() + b" \r\nConnection: "
    result += b"close\r\n" if close else b"keep-alive\r\n"
    if status not in (204, 304):
        result += b"Content-Length: " + str(len(body)).encode() + b"\r\n"
    if status not in (204, 205, 304):
        result += b"Content-Type: application/octet-stream\r\n"
    return result + b"\r\n" + (b"" if head else body)


def _one(program, scenario, request, response, stdout=b""):
    with subprocess.Popen([program, scenario], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                assert selector.select(5), "listener did not start"
                port = int(proc.stdout.readline())
                assert proc.stdout.readline() == b"ready\n"
                with socket.create_connection(("127.0.0.1", port), timeout=5) as peer:
                    peer.sendall(request)
                    if scenario == "reset":
                        assert selector.select(5), "request was not read"
                        assert proc.stdout.readline() == b"responding\n"
                        peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("@ii", 1, 0))
                        peer.close()
                        proc.stdin.write(b"go\n")
                        proc.stdin.flush()
                    else:
                        peer.shutdown(socket.SHUT_WR)
                        seen = bytearray()
                        while True:
                            chunk = peer.recv(16384)
                            if not chunk:
                                break
                            seen.extend(chunk)
                            assert len(seen) <= len(response), (scenario, len(seen), len(response))
                        assert seen == response, (scenario, seen[:256], response[:256])
            out, err = proc.communicate(timeout=6)
            assert (proc.returncode, out, err) == (0, stdout, b""), scenario
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            proc.communicate()
            raise


def check(program):
    body = bytes(range(256)) * 30
    _one(program, "many", b"".join([
        _request(b"HEAD", b"/head"),
        _request(b"POST", b"/post", body=body),
        _request(b"GET", b"/204"),
        _request(b"GET", b"/205"),
        _request(b"GET", b"/304"),
        _request(b"GET", b"/v10", version=b"1.0", option=b"Keep-Alive"),
        _request(b"GET", b"/last", version=b"1.0"),
    ]), b"".join([
        _response(200, head=True),
        _response(200, body=body),
        _response(204, body=b""),
        _response(205, body=b""),
        _response(304, body=b""),
        _response(200, version=b"1.0"),
        _response(200, version=b"1.0", close=True),
    ]))
    _one(program, "cap", _request(b"GET", b"/one") + _request(b"GET", b"/two") + _request(b"GET", b"/ignored"),
         _response(200) + _response(200, close=True))
    for target, option in ((b"/force", b""), (b"/peer", b"keep-alive, Close")):
        _one(program, "closing", _request(b"GET", target, option=option) + _request(b"GET", b"/ignored"),
             _response(200, close=True))
    for target in (b"/bad-status", b"/bad-204", b"/bad-type", b"/too-large"):
        _one(program, "invalid", _request(b"GET", target) + _request(b"GET", b"/ignored"), b"", b"rejected\n")
    _one(program, "tunnel", _request(b"CONNECT", b"/not-a-tunnel"), b"", b"rejected\n")
    _one(program, "reset", _request(b"GET", b"/reset"), b"", b"reset\n")
