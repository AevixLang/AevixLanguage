"""Check the exact native adapter against Python POSIX stat and real fixtures."""
import concurrent.futures
import ctypes as c
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile

INSPECT, TARGET, TEMP, DELETE = range(4)
OK, INVALID, LIMIT, MISSING, DENIED, NOTDIR, NOTEMPTY, LOOP, IO, UNAVAILABLE = range(10)
REGULAR, DIRECTORY, SYMLINK, FIFO, SOCKET, DEVICE, OTHER = range(7)


def verify(library, scratch):
    call = c.CDLL(library).__aevix_fs_path_raw
    call.argtypes = [c.c_int32, c.c_void_p, c.c_int32,
                     c.POINTER(c.c_void_p), c.POINTER(c.c_int32)]
    call.restype = None

    def raw(operation, path):
        data = os.fsencode(path)
        result, count = c.c_void_p(), c.c_int32()
        call(operation, data, len(data), c.byref(result), c.byref(count))
        assert 1 <= count.value <= 4097
        wire = c.string_at(result.value, count.value)
        return wire[0], wire[1:]

    def inspect(operation, path, expected_kind):
        status, wire = raw(operation, path)
        assert status == OK and len(wire) == 11
        kind, mode, size = struct.unpack(">BHQ", wire)
        reference = os.lstat(path) if operation == INSPECT else os.stat(path)
        assert kind == expected_kind
        assert mode == stat.S_IMODE(reference.st_mode)
        assert size == (reference.st_size if kind == REGULAR else 0)
        return mode

    with tempfile.TemporaryDirectory(dir=scratch) as area:
        root = Path(area)
        parent = root / "parent"
        parent.mkdir()
        file = root / "payload"
        file.write_bytes(b"one\x00two")
        file.chmod(0o640)
        link = root / "link"
        link.symlink_to(file)
        broken = root / "broken"
        broken.symlink_to(root / "absent")
        loop = root / "loop"
        loop.symlink_to(loop)
        dir_link = root / "linked_parent"
        dir_link.symlink_to(parent, target_is_directory=True)
        fifo = root / "fifo"
        os.mkfifo(fifo)

        assert inspect(INSPECT, file, REGULAR) == 0o640
        inspect(INSPECT, parent, DIRECTORY)
        inspect(INSPECT, link, SYMLINK)
        inspect(TARGET, link, REGULAR)
        inspect(INSPECT, broken, SYMLINK)
        inspect(INSPECT, dir_link, SYMLINK)
        inspect(TARGET, dir_link, DIRECTORY)
        inspect(INSPECT, fifo, FIFO)
        assert raw(TARGET, broken) == (MISSING, b"")
        assert raw(TARGET, loop) == (LOOP, b"")
        assert raw(INSPECT, os.fspath(dir_link) + "/") == (INVALID, b"")
        assert raw(DELETE, os.fspath(dir_link) + "/") == (INVALID, b"")
        assert raw(DELETE, dir_link) == (NOTDIR, b"")
        assert dir_link.is_symlink() and parent.is_dir()
        assert raw(INSPECT, b"abc\x00tail") == (INVALID, b"")
        assert raw(INSPECT, b"x" * 4097) == (LIMIT, b"")
        assert raw(TEMP, b"x" * 4090) == (LIMIT, b"")
        assert raw(TEMP, file) == (NOTDIR, b"")
        assert raw(TEMP, root / "absent") == (MISSING, b"")
        assert raw(DELETE, "/") == (INVALID, b"")
        assert raw(DELETE, os.fspath(parent) + "/.") == (INVALID, b"")

        def create(index):
            status, new_path = raw(TEMP, os.fspath(parent) + ("/" if index % 2 else ""))
            assert status == OK
            p = Path(os.fsdecode(new_path))
            assert p.parent == parent and p.name.startswith("aevix-")
            assert inspect(INSPECT, p, DIRECTORY) & 0o077 == 0
            return p

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as threads:
            dirs = list(threads.map(create, range(16)))
        assert len(set(dirs)) == 16

        extra = dirs[0] / "keep"
        extra.write_bytes(b"keep")
        assert raw(DELETE, dirs[0]) == (NOTEMPTY, b"")
        assert extra.read_bytes() == b"keep"
        extra.unlink()
        for p in dirs:
            assert raw(DELETE, p) == (OK, b"")
            assert raw(DELETE, p) == (MISSING, b"")
        assert not list(parent.iterdir())

    print("filesystem native oracle ok: metadata, symlinks, errors, 16 private directories")


if __name__ == "__main__":
    verify(sys.argv[1], sys.argv[2])
