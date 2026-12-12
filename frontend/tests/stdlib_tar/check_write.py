"""Check an Aevix USTAR encoder using Python's independent tar reader."""
import io
from pathlib import Path
import subprocess
import sys
import tarfile


def check(program):
    result = subprocess.run([program], capture_output=True, timeout=10)
    assert (result.returncode, result.stderr) == (0, b"")
    assert result.stdout == subprocess.check_output([program], timeout=10)
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
        members = archive.getmembers()
        assert len(members) == 3
        assert members[0].name == "a" and members[0].isdir()
        assert members[1].name == "a/data.bin" and archive.extractfile(members[1]).read() == b"A\x00\xffB"
        assert members[2].name == "x/" + "y" * 99
        assert archive.extractfile(members[2]).read() == b"short-prefix"
        assert all(m.mtime == 0 for m in members)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
    print("PASS deterministic USTAR encoder against Python")
