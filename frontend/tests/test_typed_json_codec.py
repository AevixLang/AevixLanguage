"""Build once with the selected Aevix CLI and check the static JSON codec."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).with_name('typed_json_codec')
CLI = Path(os.environ.get('AEVIX_TEST_CLI', ROOT / 'aevix'))


@pytest.mark.parametrize("mode", ["debug", "release", "sos"])
def test_go_generated_codec(tmp_path, mode):
    tmp = tmp_path
    aevix = CLI
    compile_env = dict(os.environ, AEVIX_OBJECT_CACHE="0")
    compile_env.pop("AEVIX_SOS", None)
    model = HERE / "model.aev"
    codec = tmp / "batch_codec.aev"
    command = [aevix, "json-codec", "--root", "Batch"]
    create = subprocess.run([*command, "-o", codec, model], cwd=tmp, capture_output=True, timeout=15)
    assert (create.returncode, create.stdout, create.stderr) == (0, b"", b""), create
    expected = subprocess.check_output([*command, model], cwd=tmp, timeout=15)
    assert codec.read_bytes() == expected
    overwrite = subprocess.run([*command, "-o", codec, model], cwd=tmp, capture_output=True, timeout=15)
    assert overwrite.returncode == 1 and b"already exists" in overwrite.stderr
    assert codec.read_bytes() == expected
    invalid = tmp / "invalid.aev"
    invalid.write_text("pub struct Batch { field: Missing }", encoding="utf-8")
    nonexistent = tmp / "no-partial.aev"
    rejected = subprocess.run([*command, "-o", nonexistent, invalid], cwd=tmp, capture_output=True, timeout=15)
    assert rejected.returncode == 1 and b"Batch.field" in rejected.stderr
    assert not nonexistent.exists()
    shutil.copyfile(HERE / "check.aev", tmp / "main.aev")
    (tmp / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    exe = tmp / "codec-check"
    flags = ["--mode", "debug" if mode == "debug" else "release"]
    if mode == "sos":
        flags.append("--sos")
    built = subprocess.run([aevix, "build", *flags, "-o", str(exe)], cwd=tmp,
                           env=compile_env, capture_output=True, timeout=60)
    assert built.returncode == 0, built.stderr.decode(errors="replace")

    def run(data, status=0):
        (tmp / "input.json").write_bytes(data)
        result = subprocess.run([exe], cwd=tmp, capture_output=True, timeout=10)
        assert result.returncode == status and not result.stderr, result
        return result.stdout

    raw = br'{"customer":{"priority":-2147483648,"active":false},"orders":[{"description":"nul\u0000 rocket\uD83D\uDE80","amount":9223372036854775807},{"amount":-9223372036854775808,"description":"\"a\\b\t"}]}'
    canonical = run(raw)
    assert json.loads(canonical) == json.loads(raw)
    assert canonical.startswith(b'{"orders":[{"amount":9223372036854775807,')
    assert run(canonical) == canonical and b"\\u0000" in canonical
    assert run(b'{"orders":[],"customer":{"active":true,"priority":2147483647}}') == (
        b'{"orders":[],"customer":{"active":true,"priority":2147483647}}\n'
    )

    def document(orders, priority=b"1"):
        return b'{"orders":[' + orders + b'],"customer":{"active":true,"priority":' + priority + b'}}'

    negative = [
        (document(b'{"description":"missing"}'), 1, b"Missing", b"$.orders[0].amount"),
        (document(b'{"amount":null,"description":"x"}'), 1, b"Null", b"$.orders[0].amount"),
        (document(b'{"amount":5.0,"description":"x"}'), 1, b"InvalidInteger", b"$.orders[0].amount"),
        (document(b'{"amount":5e0,"description":"x"}'), 1, b"InvalidInteger", b"$.orders[0].amount"),
        (document(b'{"amount":9223372036854775808,"description":"x"}'), 1, b"IntegerRange", b"$.orders[0].amount"),
        (document(b'{"amount":-9223372036854775809,"description":"x"}'), 1, b"IntegerRange", b"$.orders[0].amount"),
        (document(b"", b"2147483648"), 1, b"IntegerRange", b"$.customer.priority"),
        (document(b"", b"-2147483649"), 1, b"IntegerRange", b"$.customer.priority"),
        (document(b'{"amount":1,"description":"a"},{"amount":"1","description":"b"}'), 1,
         b"WrongKind", b"$.orders[1].amount"),
        (document(br'{"amount":1,"\u0061mount":2,"description":"x"}'), 1,
         b"Duplicate", b"$.orders[0].amount"),
        (document(br'{"unknown\u0000.key":1,"amount":7,"description":"a"}'), 1,
         b"Unknown", br'$.orders[0]["unknown\u0000.key"]'),
        (document(br'{"amount":1,"description":"\uD800"}'), 1, b"InvalidString", b"$.orders[0].description"),
        (document(br'{"\uD800":1}'), 1, b"InvalidString", b"$.orders[0]"),
        (document(b",".join([b'{"amount":1,"description":""}'] * 4097)), 1, b"Limit", b"$.orders"),
        (b'{"orders":[}', 1, b"Syntax", b"$"),
        (b"null", 1, b"Null", b"$"),
        (b"invalid-encoder-test", 2, b"InvalidString", b"$.orders[0].description"),
        (b"encoder-budget-test", 2, b"Limit", b"$.orders[0].description"),
    ]
    for data, status, code, path in negative:
        lines = run(data, status).splitlines()
        assert len(lines) == 3 and lines[:2] == [code, path], (code, path, lines)
        offset = int(lines[-1])
        assert (offset == -1 if status == 2 else 0 <= offset < len(data)), (offset, status, path)

    (tmp / "escape.aev").write_text(
        'import "./batch_codec.aev" as batch;\n'
        'let result = batch.decode("{}");\n'
        'epoch { result = batch.decode("{}"); }\n', encoding="utf-8",
    )
    escaped = subprocess.run([aevix, "check", tmp / "escape.aev"], cwd=tmp,
                             env=compile_env, capture_output=True, timeout=15)
    assert escaped.returncode == 1 and b"value assigned outside its epoch" in escaped.stderr, escaped
