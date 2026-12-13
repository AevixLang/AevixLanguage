"""The codec-generator schema wire is independent of the normal frontend AST."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(os.environ.get("AEVIX_TEST_FRONTEND", ROOT / "backend/build/aevix-frontend")).resolve()


def run(project, *args):
    return subprocess.run([FRONTEND, *args], cwd=project, capture_output=True, timeout=10)


def test_json_model_schema_has_no_ast_sidecar(tmp_path):
    source = tmp_path / "model.aev"
    source.write_text(
        "// Source order is significant.\npub struct Item { z: i64, a: string }\n"
        "pub struct Batch { entries: Item[] }\n",
        encoding="utf-8",
    )
    schema = run(tmp_path, "--json-model-schema", source)
    assert schema.returncode == 0 and not schema.stderr, schema
    assert schema.stdout == run(tmp_path, "--json-model-schema", source).stdout
    assert json.loads(schema.stdout) == {
        "schema": 1,
        "records": [
            {
                "name": "Item", "line": 2, "byte_column": 5,
                "fields": [{"name": "z", "type": "i64"}, {"name": "a", "type": "string"}],
            },
            {
                "name": "Batch", "line": 3, "byte_column": 5,
                "fields": [{"name": "entries", "type": "Item[]"}],
            },
        ],
    }
    assert list(tmp_path.iterdir()) == [source]
    ordinary = tmp_path / "ordinary.json"
    assert run(tmp_path, "--parse-only", source, "-o", ordinary).returncode == 0
    assert json.loads(ordinary.read_text(encoding="utf-8"))["schemaVersion"] == 9
    assert ordinary.with_suffix(".json.sources.json").is_file()


@pytest.mark.parametrize(("data", "diagnostic"), [
    (b"struct Private { field: int }\n", b"only public, non-generic struct declarations"),
    (b"pub struct Model<T> { value: T }\n", b"only public, non-generic struct declarations"),
    (b"pub struct Good { value: int }\nimport \"./missing.aev\";\n", b"only public"),
    (b"pub struct Good { value: int }\nprint 17;\n", b"only public"),
    (b"pub struct Model { value: int, value: string }\n", b"duplicate JSON model field"),
    (b"pub struct Model { value: int }\x00", b"contains a NUL byte"),
    pytest.param(b" " * (256 * 1024 + 1), b"exceeds 256 KiB", id="oversized-model"),
])
def test_bad_model_emits_no_partial_schema(tmp_path, data, diagnostic):
    source = tmp_path / "bad.aev"
    source.write_bytes(data)
    result = run(tmp_path, "--json-model-schema", source)
    assert result.returncode == 1 and not result.stdout and diagnostic in result.stderr, result


def test_schema_mode_rejects_bad_invocation(tmp_path):
    bad = run(tmp_path, "--json-model-schema")
    assert bad.returncode == 2 and not bad.stdout and b"Usage:" in bad.stderr, bad
    directory = run(tmp_path, "--json-model-schema", tmp_path)
    assert directory.returncode == 1 and not directory.stdout and b"regular file" in directory.stderr, directory
