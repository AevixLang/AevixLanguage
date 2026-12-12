"""Independent zipfile + byte-layout verification of the Aevix Store writer."""
from __future__ import annotations

import argparse
import binascii
import io
import stat
import struct
import zipfile
from pathlib import Path

LOCAL = struct.Struct("<4s5H3I2H")
CENTRAL = struct.Struct("<4s6H3I5H2I")
EOCD = struct.Struct("<4s4H2IH")
SAMPLES = (
    ("отчёты/", b"", True),
    ("отчёты/numbers.txt", b"123456789", False),
    ("raw.bin", b"A\x00\xff\x80\n", False),
    ("empty", b"", False),
)


def verify_zip(blob: bytes, samples: tuple) -> None:
    with zipfile.ZipFile(io.BytesIO(blob), "r") as zf:
        assert zf.testzip() is None
        assert zf.comment == b""
        assert zf.namelist() == [name for name, _, _ in samples]
        for item, (name, data, directory) in zip(zf.infolist(), samples):
            assert item.is_dir() == directory
            assert item.compress_type == zipfile.ZIP_STORED
            assert item.create_system == 3
            assert item.create_version == item.extract_version == 20
            assert item.date_time == (1980, 1, 1, 0, 0, 0)
            assert item.flag_bits == 0x0800
            assert item.extra == item.comment == b""
            unix_mode = stat.S_IFDIR | 0o700 if directory else stat.S_IFREG | 0o600
            assert item.external_attr == unix_mode << 16 | (16 if directory else 0)
            assert item.file_size == item.compress_size == len(data)
            assert item.CRC == binascii.crc32(data)
            assert zf.read(name) == data

    end_at = len(blob) - EOCD.size
    sig, disk, first_disk, disk_count, count, size, offset, comment = EOCD.unpack_from(blob, end_at)
    assert (sig, disk, first_disk, disk_count, count, comment) == (
        b"PK\x05\x06", 0, 0, len(samples), len(samples), 0
    )
    assert offset + size == end_at

    local_at, central_at = 0, offset
    for name, data, directory in samples:
        wire = name.encode("utf-8")
        n = len(wire)
        crc, count = binascii.crc32(data), len(data)
        mode = stat.S_IFDIR | 0o700 if directory else stat.S_IFREG | 0o600
        assert LOCAL.unpack_from(blob, local_at) == (
            b"PK\x03\x04", 20, 0x0800, 0, 0, 33, crc, count, count, n, 0
        )
        payload_at = local_at + LOCAL.size + n
        assert blob[payload_at - n:payload_at] == wire
        assert blob[payload_at:payload_at + count] == data
        assert CENTRAL.unpack_from(blob, central_at) == (
            b"PK\x01\x02", 0x0314, 20, 0x0800, 0, 0, 33, crc, count, count,
            n, 0, 0, 0, 0, mode << 16 | (16 if directory else 0), local_at
        )
        end_name = central_at + CENTRAL.size + n
        assert blob[end_name - n:end_name] == wire
        local_at, central_at = payload_at + count, end_name

    assert local_at == offset
    assert central_at == end_at


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("empty_archive", type=Path)
    args = parser.parse_args()
    verify_zip(args.archive.read_bytes(), SAMPLES)
    verify_zip(args.empty_archive.read_bytes(), ())
    assert args.empty_archive.stat().st_size == 22
    print("python zipfile and ZIP wire layout: ok")


if __name__ == "__main__":
    main()
