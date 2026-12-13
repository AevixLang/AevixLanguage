"""Check the exact native adapter against Python and published known answers."""
import ctypes as c
import hashlib
import hmac
import random
import sys
import zlib

OK, INVALID, LIMIT = 0, 1, 2
SHA, CRC, MAC = 0, 1, 2
CAP, KEY_CAP = 16 * 1024 * 1024, 4096


def verify(path):
    lib = c.CDLL(path)
    call = lib.__aevix_hash_digest_raw
    call.argtypes = [c.c_int32, c.c_void_p, c.c_int32, c.c_void_p, c.c_int32,
                     c.POINTER(c.c_void_p), c.POINTER(c.c_int32)]
    call.restype = None

    def raw(operation, data, size, key, key_size):
        out, used = c.c_void_p(), c.c_int32()
        call(operation, data, size, key, key_size, c.byref(out), c.byref(used))
        assert 1 <= used.value <= 33
        wire = c.string_at(out.value, used.value)
        return wire[0], wire[1:]

    def digest(operation, data, key=b""):
        return raw(operation, data, len(data), key, len(key))

    def crc(data):
        return zlib.crc32(data).to_bytes(4, "big")

    def mac(key, data):
        return hmac.digest(key, data, "sha256")

    assert digest(SHA, b"abc") == (
        OK, bytes.fromhex("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    )
    assert digest(CRC, b"123456789") == (OK, bytes.fromhex("cbf43926"))
    # RFC 4231 test case 1.
    assert digest(MAC, b"Hi There", bytes([11]) * 20) == (
        OK, bytes.fromhex("b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7")
    )

    rng = random.Random(18)
    def random_bytes(count):
        return bytes(rng.getrandbits(8) for _ in range(count))

    vectors = [b"", b"\x00\x80\xff\x00", bytes(range(256)), b"a" * CAP]
    vectors += [random_bytes(n) for n in (1, 31, 32, 63, 64, 65, 73, 255, 512, 2048)]
    keys = [b"\x00", bytes(range(256)), b"\x80" * KEY_CAP, random_bytes(65)]
    for data in vectors:
        assert digest(SHA, data) == (OK, hashlib.sha256(data).digest())
        assert digest(CRC, data) == (OK, crc(data))
        for key in keys:
            assert digest(MAC, data, key) == (OK, mac(key, data))

    assert raw(SHA, None, 0, None, 0) == (OK, hashlib.sha256(b"").digest())
    assert raw(CRC, None, 0, None, 0) == (OK, crc(b""))
    assert digest(MAC, b"data", b"") == (INVALID, b"")
    assert digest(SHA, b"data", b"unexpected key") == (INVALID, b"")
    assert raw(42, None, 0, None, 0) == (INVALID, b"")
    assert raw(SHA, None, -1, None, 0) == (INVALID, b"")
    assert raw(SHA, None, 1, None, 0) == (INVALID, b"")
    assert raw(MAC, b"data", 4, None, 1) == (INVALID, b"")
    assert raw(SHA, b"data", CAP + 1, None, 0) == (LIMIT, b"")
    assert raw(MAC, b"data", 4, b"key", KEY_CAP + 1) == (LIMIT, b"")
    print(f"hash native oracle ok: {len(vectors) * (2 + len(keys))} Python comparisons")


if __name__ == "__main__":
    verify(sys.argv[1])
