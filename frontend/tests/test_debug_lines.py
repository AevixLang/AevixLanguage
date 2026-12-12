"""Opt-in native source tables must use the real file of each statement."""

import os
import subprocess

from test_arrays import BACKEND_BIN, NATIVE_FRONTEND, OPT


def test_source_debug_includes_imported_file_and_is_opt_in(tmp_path):
    frontend = os.environ.get("AEVIX_TEST_DEBUG_FRONTEND", NATIVE_FRONTEND)
    backend = os.environ.get("AEVIX_TEST_DEBUG_BACKEND", BACKEND_BIN)
    env = dict(os.environ)
    env.pop("AEVIX_SOS", None)
    helper = tmp_path / "helper.aev"
    helper.write_text(
        "struct Point { flag: bool, column: int, height: f64 }\n"
        "pub func next(value: int): int {\n"
        "    let tally = value + 1;\n"
        "    let location = Point { true, tally, 3.25 };\n"
        "    return location.column;\n}\n",
        encoding="utf-8",
    )
    entry = tmp_path / "main.aev"
    entry.write_text(
        'import "helper.aev" as helper;\n'
        "let result = helper.next(41);\nprint result;\n",
        encoding="utf-8",
    )
    ast = tmp_path / "ast.json"
    subprocess.run([frontend, str(entry), "-o", str(ast)], cwd=tmp_path, check=True, env=env)
    command = [backend, str(ast), str(entry)]
    debug = subprocess.run(
        command + ["--source-debug"], cwd=tmp_path, check=True, capture_output=True, env=env
    ).stdout
    ordinary = subprocess.run(
        command, cwd=tmp_path, check=True, capture_output=True, env=env
    ).stdout
    assert b"!llvm.dbg.cu" not in ordinary
    assert b'DIFile(filename: "helper.aev"' in debug
    assert b'DIFile(filename: "main.aev"' in debug
    assert b"DILocation(line: 3, column: 5" in debug
    assert b'DILocalVariable(name: "value", arg: 1' in debug
    assert b'DILocalVariable(name: "tally"' in debug
    assert b"DILexicalBlock(" in debug
    assert b"DW_ATE_signed" in debug
    assert b'DICompositeType(tag: DW_TAG_structure_type, name: "Point"' in debug
    assert b'DIDerivedType(tag: DW_TAG_member, name: "column"' in debug
    assert b'DIDerivedType(tag: DW_TAG_member, name: "height"' in debug
    subprocess.run(
        [OPT, "-passes=verify", "-disable-output", "-"], input=debug, check=True, env=env
    )
    (tmp_path / "ast.json.sources.json").unlink()
    missing = subprocess.run(
        command + ["--source-debug"], cwd=tmp_path, capture_output=True, env=env
    )
    assert missing.returncode != 0
    assert b"requires a frontend source map" in missing.stderr
    assert missing.stdout == b""
