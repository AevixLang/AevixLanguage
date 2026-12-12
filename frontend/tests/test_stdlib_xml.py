"""Aevix XML pull events and writer vs Python's independent XML parser."""
import os
from pathlib import Path
import shutil
import subprocess
from xml.etree import ElementTree

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = Path(os.environ.get("AEVIX_TEST_STDLIB", HERE / "stdlib" if (HERE / "stdlib").is_dir() else ROOT / "stdlib"))


@pytest.mark.parametrize("name", ["reader", "writer"])
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_stdlib_xml(tmp_path, name, mode, flags):
    shutil.copyfile(HERE / "stdlib_xml" / f"{name}.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_xml"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "xml_check"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=20)
    assert (check.returncode, check.stderr) == (0, b""), check.stdout
    if name == "reader":
        assert check.stdout == b"xml reader ok\n"
    else:
        root = ElementTree.fromstring(check.stdout)
        assert root.tag == "root" and root.attrib == {"a": '名&<>"\'\t\n\r'}
        assert [(node.tag, node.text) for node in root] == [("子", "hello & <雪>\r🙂"), ("empty", None)]
