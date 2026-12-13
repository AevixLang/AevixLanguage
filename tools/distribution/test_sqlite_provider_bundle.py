"""Check opt-in static SQLite is strictly pinned and included in signed core."""
import json
import tarfile

import pytest

from build_locked_sqlite import source_lock
from build_bundle import (
    LLVM_COMPONENT_PATHS, SQLITE_INSTALL, SQLITE_MODULE, SQLITE_NOTICE, SQLITE_PROVENANCE,
    digest, emit_split_packages, stage_sqlite_provider,
)


def inputs(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    for name in ("libaevix-sqlite.a", "libsqlite3.a"):
        (source / name).write_bytes(b"!<arch>\nexample fixture")
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    proof = source_lock()
    proof.update(target="Darwin-arm64", static_sha256=digest(source / "libsqlite3.a"))
    (compiled / "provider.json").write_text(json.dumps(proof))
    module = tmp_path / "sqlite.aev"
    module.write_text("pub enum Error { Sql }\n")
    return source, compiled, module


def test_sqlite_is_not_staged_by_discovering_archives(tmp_path):
    source, _, module = inputs(tmp_path)
    stage = tmp_path / "stage"
    assert stage_sqlite_provider(source, None, module, stage, "darwin-arm64") is None
    assert not stage.exists()


def test_sqlite_payload_goes_only_to_core(tmp_path):
    source, compiled, module = inputs(tmp_path)
    stage = tmp_path / "stage"
    for rel in LLVM_COMPONENT_PATHS:
        directory = stage / rel
        directory.mkdir(parents=True)
        (directory / "fixture").write_bytes(b"synthetic LLVM")
    result = stage_sqlite_provider(source, compiled, module, stage, "darwin-arm64")
    paths = (SQLITE_INSTALL / "libsqlite3.a", SQLITE_INSTALL / "libaevix-sqlite.a",
             SQLITE_MODULE, SQLITE_NOTICE, SQLITE_PROVENANCE)
    assert result["files"] == {p.as_posix(): digest(stage / p) for p in paths}
    split = tmp_path / "split"
    index = emit_split_packages(stage, split, "0.19.0", "darwin-arm64", "ab" * 32)
    with tarfile.open(split / index["core"]["asset"]) as core, tarfile.open(split / index["llvm"]["asset"]) as llvm:
        assert all(p.as_posix() in core.getnames() for p in paths)
        assert all(p.as_posix() not in llvm.getnames() for p in paths)


def test_different_archive_or_architecture_is_rejected_before_staging(tmp_path):
    source, compiled, module = inputs(tmp_path)
    stage = tmp_path / "stage"
    with pytest.raises(ValueError, match="target"):
        stage_sqlite_provider(source, compiled, module, stage, "linux-amd64")
    with (source / "libsqlite3.a").open("ab") as archive:
        archive.write(b"changed")
    with pytest.raises(ValueError, match="differs from"):
        stage_sqlite_provider(source, compiled, module, stage, "darwin-arm64")
    assert not stage.exists()
