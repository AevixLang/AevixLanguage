"""Offline POSIX clock adapter oracle; never changes the actual system clock."""
import ctypes as c
import struct
import sys
import time

NANOS = 1_000_000_000


def verify(library):
    lib = c.CDLL(library)
    read = lib.__aevix_time_realtime_raw
    read.argtypes = [c.POINTER(c.c_void_p), c.POINTER(c.c_int32)]
    read.restype = None
    lib.aevix_realtime_test_mode.argtypes = [c.c_int]
    lib.aevix_realtime_test_mode.restype = None
    lib.aevix_realtime_test_calls.restype = c.c_int

    def sample(mode):
        lib.aevix_realtime_test_mode(mode)
        out, count = c.c_void_p(), c.c_int32()
        read(c.byref(out), c.byref(count))
        assert lib.aevix_realtime_test_calls() == 1
        assert count.value in (1, 13)
        wire = c.string_at(out.value, count.value)
        if count.value == 1:
            return (wire[0],)
        status, seconds, nanos = struct.unpack(">BqI", wire)
        assert status == 0 and 0 <= nanos < NANOS
        return status, seconds, nanos

    for mode, expected in {
        1: (0, -1, 500_000_000),
        2: (0, -(1 << 63), 999_999_999),
        3: (0, (1 << 63) - 1, 0),
        4: (1,),
        5: (2,),
        6: (3,),
        7: (3,),
    }.items():
        assert sample(mode) == expected

    for _ in range(10):
        before = time.time_ns()
        _, seconds, nanos = sample(0)
        after = time.time_ns()
        # A concurrently adjusted wall clock must not make this a monotonicity test.
        observed = seconds * NANOS + nanos
        assert min(before, after) - 10 * NANOS <= observed <= max(before, after) + 10 * NANOS
    print("wall clock native oracle ok: seven injected cases plus ten realtime samples")


if __name__ == "__main__":
    verify(sys.argv[1])
