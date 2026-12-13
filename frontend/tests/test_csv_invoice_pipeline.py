"""A native streaming report keeps output ordered and never publishes partial data."""
import csv
import io
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.parametrize("flags", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_invoice_report_order_and_rollback(tmp_path, flags):
    shutil.copyfile(ROOT / "examples/csv-invoices/main.aev", tmp_path / "main.aev")
    shutil.copyfile(ROOT / "examples/csv-invoices/aevix.toml", tmp_path / "aevix.toml")
    compiler_root = Path(os.environ.get("AEVIX_CSV_TEST_ROOT", ROOT))
    executable = tmp_path / "invoices"
    build = subprocess.run(
        [CLI, "-root", compiler_root, "build", *flags, "-o", executable],
        cwd=tmp_path, env=dict(os.environ, AEVIX_OBJECT_CACHE="0"),
        capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")

    source = tmp_path / "sales.csv"
    output = tmp_path / "report.csv"
    sample = io.StringIO(newline="")
    writer = csv.writer(sample, quoting=csv.QUOTE_ALL)
    writer.writerow(("quantity", "unit_cents"))
    pairs = [(9999, 9999999), (1, 0)] + [(i % 9999 + 1, i * 127) for i in range(4099)]
    writer.writerows(pairs)
    sales = sample.getvalue().encode("ascii")
    source.write_bytes(sales)
    expected = b"row,subtotal_cents\n" + b"".join(
        f"{i},{quantity * price}\n".encode("ascii") for i, (quantity, price) in enumerate(pairs, 1)
    )

    def run(*extra):
        return subprocess.run([executable, source, output, *map(str, extra)],
                              cwd=tmp_path, capture_output=True, timeout=20)

    for workers, chunk in ((1, 4096), (2, 31), (4, 4096)):
        check = run(workers, 30000, chunk)
        assert (check.returncode, check.stdout, check.stderr) == (0, b"", b""), check
        assert output.read_bytes() == expected
        assert not list(tmp_path.glob(".*.aevix*"))

    for workers in (1, 4):
        for suffix, error in ((b'1,"malformed\n', b"Input"), (b"10,nope\n", b"Row")):
            source.write_bytes(sales + suffix)
            stop = run(workers, 30000, 31)
            assert stop.returncode == 1 and stop.stdout.startswith(error), stop
            assert output.read_bytes() == expected
            assert not list(tmp_path.glob(".*.aevix*"))

    source.write_bytes(sales + sales.split(b"\r\n", 1)[1] * 8)
    stop = run(4, 1, 31)
    assert stop.returncode == 1 and stop.stdout.startswith(b"Deadline"), stop
    assert output.read_bytes() == expected
    assert not list(tmp_path.glob(".*.aevix*"))
    output.unlink()
    source.write_bytes(b"wrong,header\n")
    stop = run()
    assert stop.returncode == 1 and stop.stdout.startswith(b"Header"), stop
    assert not output.exists()
    assert not list(tmp_path.glob(".*.aevix*"))
