"""Standard-library-only fixture and outcome check for ZIP restore."""
from pathlib import Path
import subprocess
import sys
import warnings
import zipfile


def prepare(root):
    root.mkdir()
    with zipfile.ZipFile(root / "valid.zip", "w") as archive:
        archive.writestr("folder/", b"")
        archive.writestr("folder/raw.bin", b"A\x00\xffz")
        archive.writestr("fixture.txt", b"abc" * 400, compress_type=zipfile.ZIP_DEFLATED)
    data = bytearray((root / "valid.zip").read_bytes())
    with zipfile.ZipFile(root / "valid.zip") as archive:
        at = archive.getinfo("folder/raw.bin").header_offset
    start = at + 30 + int.from_bytes(data[at+26:at+28], "little") + int.from_bytes(data[at+28:at+30], "little")
    data[start] ^= 1
    (root / "bad-content.zip").write_bytes(data)
    for name, entries in (
        ("path", [("folder/../outside", b"x")]),
        ("duplicate", [("same", b"x"), ("same", b"y")]),
        ("conflict", [("same/child", b"x"), ("same", b"y")]),
    ):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(root / (name + ".zip"), "w") as archive:
                for key, value in entries:
                    archive.writestr(key, value)
    with zipfile.ZipFile(root / "link.zip", "w") as archive:
        entry = zipfile.ZipInfo("link")
        entry.create_system = 3
        entry.external_attr = 0o120777 << 16
        archive.writestr(entry, b"elsewhere")


def check(program, cwd):
    prepare(cwd / "fixtures")
    output = cwd / "output"
    (output / "existing").mkdir(parents=True)
    (output / "existing" / "keep").write_bytes(b"untouched")
    process = subprocess.run([program], cwd=cwd, capture_output=True, timeout=15)
    assert (process.returncode, process.stdout, process.stderr) == (0, b"zip restore ok\n", b""), process
    assert {p.name for p in output.iterdir()} == {"existing", "fresh"}
    assert (output / "existing" / "keep").read_bytes() == b"untouched"
    assert (output / "fresh" / "folder" / "raw.bin").read_bytes() == b"A\x00\xffz"
    assert (output / "fresh" / "fixture.txt").read_bytes() == b"abc" * 400


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), Path.cwd())
