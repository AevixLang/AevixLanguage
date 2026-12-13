"""gzip compatibility against Python/zlib with bounded rejection cases."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile


def check(probe):
    def run(operation, payload, max_bytes):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.bin"
            path.write_bytes(payload)
            result = subprocess.run([probe, operation, str(max_bytes), path], capture_output=True,
                                    check=True, timeout=5)
        assert not result.stderr
        line, body = result.stdout.split(b"\n", 1)
        code, size = map(int, line.split())
        assert len(body) == size
        return code, body

    raw = bytes(range(256)) * 300
    code, encoded = run("encode", raw, 1 << 20)
    assert code == 0 and gzip.decompress(encoded) == raw
    assert encoded == run("encode", raw, 1 << 20)[1]
    assert encoded[4:8] == b"\0" * 4
    reference = gzip.compress(raw, mtime=0)
    assert run("decode", reference, len(raw)) == (0, raw)
    assert run("decode", gzip.compress(b"", mtime=0), 0) == (0, b"")
    assert run("decode", reference, len(raw) - 1) == (2, b"")
    assert run("encode", raw, 1) == (2, b"")
    assert run("decode", reference[:-1], len(raw)) == (3, b"")
    changed = reference[:-8] + bytes([reference[-8] ^ 1]) + reference[-7:]
    assert run("decode", changed, len(raw)) == (3, b"")
    assert run("decode", reference + b"x", len(raw)) == (3, b"")
    assert run("decode", reference + reference, len(raw)) == (3, b"")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
    print("PASS gzip exact limits and Python compatibility")
