"""Deterministic TZif v2/v3 and negative fixtures; no timezone database needed."""
import datetime as dt
import hashlib
import io
from pathlib import Path
import struct
import sys

UTC = dt.timezone.utc
EPOCH = dt.datetime(1970, 1, 1, tzinfo=UTC)
SPRING, AUTUMN = 1710054000, 1730613600
FIRST_64, END_64 = -2208988800, 4102444800


def block(version, word, times, indices, types, descriptions,
          leaps=(), wall_flags=b"", utc_flags=b""):
    counts = (len(utc_flags), len(wall_flags), len(leaps),
              len(times), len(types), len(descriptions))
    header = b"TZif" + version + b"\0" * 15 + struct.pack(">6I", *counts)
    times_wire = b"".join(struct.pack(word, at) for at in times)
    types_wire = b"".join(struct.pack(">lBB", *kind) for kind in types)
    leap_wire = b"".join(struct.pack(word + "l", at, how) for at, how in leaps)
    return (header + times_wire + bytes(indices) + types_wire + descriptions +
            leap_wire + wall_flags + utc_flags)


def tzif(version, times, indices, types, descriptions, tail=b"",
         leaps=(), wall_flags=b"", utc_flags=b""):
    subset = [(time, index) for time, index in zip(times, indices)
              if -(1 << 31) <= time < (1 << 31)]
    return (
        block(version, ">l", [row[0] for row in subset],
              [row[1] for row in subset], types, descriptions) +
        block(version, ">q", times, indices, types, descriptions,
              leaps, wall_flags, utc_flags) + b"\n" + tail + b"\n"
    )


def cases():
    report = []
    historical = tzif(
        b"2", (FIRST_64, 0, SPRING, AUTUMN, END_64), (1, 2, 1, 2, 2),
        ((-17762, 0, 0), (-14400, 1, 4), (-18000, 0, 8)),
        b"LMT\0EDT\0EST\0", b"EST5EDT,M3.2.0,M11.1.0", wall_flags=b"\0\1\1",
        utc_flags=b"\0\0\1",
    )
    report.append(("history-v2", historical, [
        (FIRST_64 - 1, (-17762, False, "LMT")),
        (FIRST_64, (-14400, True, "EDT")),
        (-1, (-14400, True, "EDT")),
        (0, (-18000, False, "EST")),
        (SPRING - 1, (-18000, False, "EST")),
        (SPRING, (-14400, True, "EDT")),
        (AUTUMN - 1, (-14400, True, "EDT")),
        (AUTUMN, (-18000, False, "EST")),
        (END_64 - 1, (-18000, False, "EST")),
        (END_64, "outside"),
        (END_64 + 86400, "outside"),
    ]))
    empty_tail = historical[:historical.rfind(b"\n", 0, -1) + 1] + b"\n"
    report.append(("empty-tail", empty_tail, [(END_64 - 1, (-18000, False, "EST")), (END_64, "outside")]))

    quarter = tzif(b"3", (), (), ((20700, 0, 0),), b"QTR\0")
    report.append(("fixed-v3", quarter, [(-(1<<63), (20700, False, "QTR")),
                                         (-1, (20700, False, "QTR")), (0, (20700, False, "QTR")),
                                         ((1<<63)-1, (20700, False, "QTR"))]))
    report.append(("utc-footer", tzif(b"2", (), (), ((3600, 0, 0),), b"IGN\0", b"UTC0"),
                   [(-(1<<63), (0, False, "UTC")), (0, (0, False, "UTC")), ((1<<63)-1, (0, False, "UTC"))]))
    report.append(("east-footer", tzif(b"3", (), (), ((10800, 0, 0),), b"+03\0", b"<+03>-3"),
                   [(0, (10800, False, "+03")), (4102444800, (10800, False, "+03"))]))
    report.append(("west-footer", tzif(b"2", (), (), ((-18000, 0, 0),), b"EST\0", b"EST+5"),
                   [(0, (-18000, False, "EST"))]))
    report.append(("seconds-footer", tzif(b"2", (), (), ((20725, 0, 0),), b"XYZ\0", b"XYZ-5:45:25"),
                   [(0, (20725, False, "XYZ"))]))
    report.append(("edge-footer", tzif(b"3", (), (), ((-89999, 0, 0),), b"OFF\0", b"OFF24:59:59"),
                   [(0, (-89999, False, "OFF"))]))
    report.append(("unknown-footer", tzif(b"2", (), (), ((0, 0, 0),), b"-00\0", b"<-00>0"),
                   [(0, "unknown")]))
    report.append(("fixed-after-history",
                   tzif(b"2", (0, 100), (0, 1), ((0, 0, 0), (10800, 0, 4)),
                        b"OFF\0+03\0", b"<+03>-3"),
                   [(99, (0, False, "OFF")), (100, (10800, False, "+03")),
                    (4102444800, (10800, False, "+03"))]))
    for index, tail in enumerate((
        b"", b"UTC0EDT", b"EST5EDT,M3.2.0,M11.1.0", b"UTC0,garbage",
        b"UT0", b"UTC", b"<A_3>-3", b"<+03-3", b"UTC+", b"UTC25",
        b"UTC0:60", b"UTC0:00:60", b"UTC0:1", b"UTC0:03:", b"UTC0 ",
        b" UTC0", b"UTC000", b"A" * 65 + b"0",
    )):
        if not tail:
            continue  # The zero-transitions, empty-tail case remains supported by type zero.
        report.append((f"unsupported-footer-{index}",
                       tzif(b"2", (), (), ((0, 0, 0),), b"UTC\0", tail), [(0, "outside")]))
    for index, kind in enumerate(((10801, 0, 0), (10800, 1, 0), (10800, 0, 4))):
        report.append((f"inconsistent-fixed-footer-{index}",
                       tzif(b"3", (0,), (0,), (kind,), b"+03\0BAD\0", b"<+03>-3"),
                       [(-1, "malformed"), (0, "malformed")]))
    report.append(("unknown-start", tzif(b"3", (0, 86400), (1, 0), ((0, 0, 0), (1, 0, 4)), b"-00\0ONE\0"),
                   [(-1, "unknown"), (0, (1, False, "ONE")), (86400, "outside")]))
    extremes = tzif(b"3", (-(1<<63), (1<<63)-1), (0, 0), ((-1, 0, 0),), b"X\0")
    report.append(("extreme-instants", extremes, [(-(1<<63), (-1, False, "X")),
                                                   ((1<<63)-2, (-1, False, "X")), ((1<<63)-1, "outside")]))
    report.append(("empty-designation", tzif(b"2", (), (), ((0, 0, 0),), b"\0"),
                   [(0, (0, False, ""))]))
    report.append(("suffix-designation", tzif(b"2", (), (), ((0, 0, 1),), b"EST\0"),
                   [(0, (0, False, "ST"))]))

    upper = tuple(range(8192))
    report.append(("exact-transition-limit",
                   tzif(b"2", upper, (0,) * len(upper), ((0, 0, 0),), b"X\0"),
                   [(4096, (0, False, "X")), (8190, (0, False, "X")), (8191, "outside")]))

    def rejected(name, data, error="malformed"):
        report.append((name, data, [(0, error)]))

    for cut in (0, 4, 43, 44, 64):
        rejected(f"trunc-{cut}", historical[:cut])
    rejected("bad-magic", b"----" + historical[4:])
    rejected("v4", historical[:4] + b"4" + historical[5:], "version")
    rejected("v1", historical[:4] + b"\0" + historical[5:], "version")
    second_version = historical.index(b"TZif", 4) + 4
    rejected("header-mismatch", historical[:second_version] + b"3" + historical[second_version + 1:])
    rejected("transition-over-limit",
             tzif(b"2", upper + (8192,), (0,) * 8193, ((0, 0, 0),), b"X\0"), "limit")
    rejected("bad-v1-length", historical[:32] + struct.pack(">I", 8192) + historical[36:])
    rejected("count-overflow", historical[:32] + struct.pack(">I", (1<<32)-1) + historical[36:], "limit")
    rejected("too-large", b"x" * 262145, "limit")
    rejected("footer-too-large", tzif(b"2", (), (), ((0, 0, 0),), b"X\0", b"x"*1025), "limit")
    rejected("footer-nul", tzif(b"2", (), (), ((0, 0, 0),), b"X\0", b"x\0"))
    rejected("footer-unframed", historical[:-1])
    rejected("footer-extra-line", historical + b"\n")
    rejected("leaps", tzif(b"2", (), (), ((0, 0, 0),), b"X\0", leaps=((78796800, 1),)), "leap")
    rejected("repeated-time", tzif(b"2", (0, 0), (0, 0), ((0, 0, 0),), b"X\0"))
    rejected("unordered-time", tzif(b"2", (1, 0), (0, 0), ((0, 0, 0),), b"X\0"))
    rejected("out-of-range-index", tzif(b"2", (0,), (1,), ((0, 0, 0),), b"X\0"))
    rejected("out-of-range-abbr", tzif(b"2", (), (), ((0, 0, 2),), b"X\0"))
    rejected("unterminated-abbr", tzif(b"2", (), (), ((0, 0, 0),), b"X"))
    rejected("control-abbr", tzif(b"2", (), (), ((0, 0, 0),), b"\x1bX\0"))
    rejected("invalid-offset", tzif(b"2", (), (), ((-(1<<31), 0, 0),), b"X\0"))
    rejected("invalid-dst", tzif(b"2", (), (), ((0, 2, 0),), b"X\0"))
    rejected("invalid-utc-flag", tzif(b"2", (), (), ((0, 0, 0),), b"X\0", utc_flags=b"\2"))
    rejected("invalid-flag-pair", tzif(b"2", (), (), ((0, 0, 0),), b"X\0", utc_flags=b"\1"))
    return report


def verify_oracle():
    # Optional independent cross-check; core fixtures and test suite work on Python 3.8.
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    checked = 0
    for name, wire, rows in cases():
        if name not in ("history-v2", "fixed-v3", "utc-footer", "east-footer",
                        "west-footer", "seconds-footer", "fixed-after-history"):
            continue
        zone = ZoneInfo.from_file(io.BytesIO(wire), key=f"Test/{name}")
        for timestamp, expected in rows:
            if isinstance(expected, str) or not -(1<<40) <= timestamp <= 1<<40:
                continue
            local = (EPOCH + dt.timedelta(seconds=timestamp)).astimezone(zone)
            observed = (int(local.utcoffset().total_seconds()), bool(local.dst()), local.tzname())
            assert expected == observed, (name, timestamp, expected, observed)
            checked += 1
    print(f"Python zoneinfo independently matched {checked} historical and fixed-tail results")
    for key, offset, designation in (("Etc/UTC", 0, "UTC"), ("Etc/GMT-3", 10800, "+03")):
        try:
            actual = EPOCH.astimezone(ZoneInfo(key))
        except ZoneInfoNotFoundError:
            print(f"{key}: no installed data (not downloaded)")
            continue
        observed = (int(actual.utcoffset().total_seconds()), actual.tzname())
        assert observed == (offset, designation), (key, observed)
        print(f"{key}: {observed[0]} seconds, {observed[1]}")


if __name__ == "__main__":
    verify_oracle()
    for name, data, rows in cases():
        if len(sys.argv) > 1:
            root = Path(sys.argv[1])
            with (root / (name + ".tzif")).open("xb") as out:
                out.write(data)
        print(name, len(rows), hashlib.sha256(data).hexdigest())
