"""Native std:config compared with Python's TOML reader on their common subset."""
import os
from pathlib import Path
import random
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = Path(os.environ.get("AEVIX_STDLIB", ROOT / "stdlib"))

PROBE = r'''
import "std:config" as c;
let doc = c.parse(arg(0));
let issue = doc.issue;
if (issue.code != c.ConfigCode.None) {
        if (issue.code == c.ConfigCode.Syntax) { print "Syntax"; }
        if (issue.code == c.ConfigCode.Unsupported) { print "Unsupported"; }
        if (issue.code == c.ConfigCode.Duplicate) { print "Duplicate"; }
        if (issue.code == c.ConfigCode.InvalidUtf8) { print "InvalidUtf8"; }
        if (issue.code == c.ConfigCode.Limit) { print "Limit"; }
        if (issue.code == c.ConfigCode.IntegerRange) { print "IntegerRange"; }
        print issue.position;
} else {
        if (argc() == 1) { print doc.count; }
        else {
            match (c.get(doc, arg(1), arg(2))) {
                case Option.None: { print "Missing"; }
                case Option.Some(value): {
                    if (value.kind == c.ValueKind.Text) { print "Text"; print value.text; }
                    if (value.kind == c.ValueKind.Integer) { print "Integer"; print value.integer; }
                    if (value.kind == c.ValueKind.Flag) {
                        print "Flag";
                        if (value.flag) { print "true"; } else { print "false"; }
                    }
                }
            }
        }
}
'''

@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("stdlib-config")
    (tmp_path / "main.aev").write_text(PROBE, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_config"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    executable = tmp_path / "probe"
    result = subprocess.run(
        [CLI, "build", "--mode", "debug", "-o", executable],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert result.returncode == 0, (result.stderr + result.stdout).decode(errors="replace")
    return executable


def invoke(exe, source, *key):
    proc = subprocess.run([exe, source, *key], capture_output=True, timeout=5)
    assert (proc.returncode, proc.stderr) == (0, b"")
    return proc.stdout


def test_tomllib_oracle(exe):
    tomllib = pytest.importorskip("tomllib")
    rng = random.Random(180)
    doc = r"""title = "Привет # world"
literal = 'C:\tmp\data'
basic = "a\tb\nc\r\"\\d"
empty = ""
minimum = -9223372036854775808
maximum = +9_223_372_036_854_775_807
zero = -0
[ app ] # name
name = 'label'
enabled = true
[other]
enabled = false
"""
    doc += "".join(f"r{i} = {rng.randrange(-2**63, 2**63):_}\n" for i in range(32))
    doc = doc.replace("\n", "\r\n").rstrip("\r\n")
    expected = tomllib.loads(doc)
    for section, key, value in [
        (section, key, value)
        for key, value in expected.items()
        for section, key, value in (
            [(key, child, leaf) for child, leaf in value.items()]
            if isinstance(value, dict) else [("", key, value)]
        )
    ]:
        if type(value) is bool:
            output = b"Flag\n" + str(value).lower().encode()
        elif type(value) is int:
            output = b"Integer\n" + str(value).encode()
        else:
            output = b"Text\n" + value.encode()
        assert invoke(exe, doc, section, key) == output + b"\n"
    assert invoke(exe, doc, "not-found", "name") == b"Missing\n"


@pytest.mark.parametrize("source, output", [
    ("", b"0\n"),
    ("x=1\nx=2", b"Duplicate\n4\n"),
    ("[x]\n[x]", b"Duplicate\n5\n"),
    ("x=1\n[x]", b"Duplicate\n5\n"),
    ("a.b=1", b"Unsupported\n1\n"),
    ('"a"=1', b"Unsupported\n0\n"),
    ("[[a]]", b"Unsupported\n1\n"),
    ("[a.b]", b"Unsupported\n2\n"),
    ("x=[1]", b"Unsupported\n2\n"),
    ("x=1.5", b"Unsupported\n3\n"),
    ("x=0x10", b"Unsupported\n3\n"),
    ("x=0_2", b"Syntax\n4\n"),
    ("x=1__2", b"Syntax\n4\n"),
    ("x=9223372036854775808", b"IntegerRange\n20\n"),
    ("x=-9223372036854775809", b"IntegerRange\n21\n"),
    ('x="unterminated', b"Syntax\n15\n"),
    (r'x="\u0020"', b"Unsupported\n3\n"),
    ('x="""abc"""', b"Unsupported\n2\n"),
    ('x="a" b', b"Syntax\n6\n"),
    ('x=1\r', b"Syntax\n3\n"),
    (b'x="\xff"', b"InvalidUtf8\n3\n"),
    ("#" + "x" * 65536, b"Limit\n65536\n"),
])
def test_exact_errors(exe, source, output):
    assert invoke(exe, source) == output


def test_count_caps(exe):
    pairs = [f"k{i}=0\n" for i in range(256)]
    prefix = "".join(pairs)
    assert invoke(exe, prefix) == b"256\n"
    assert invoke(exe, prefix + "over=0") == f"Limit\n{len(prefix)}\n".encode()
    sections = "".join(f"[s{i}]\n" for i in range(64))
    assert invoke(exe, sections) == b"0\n"
    assert invoke(exe, sections + "[over]") == f"Limit\n{len(sections)+1}\n".encode()
