"""Typed file streams are nominal handles and clean up correctly."""

import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

SOURCE = '''
import "std:io" as io;

func copy(src: string, dst: string): Result<int,io.FsError> {
    let input = io.open_file_input(src)?;
    defer io.close_file_input_on_exit(input);
    let output = io.begin_atomic_output(dst)?;
    defer io.discard_output_on_exit(output);
    let count = 0;
    let active = true;
    let failed = false;
    let operation = io.FsOperation.Read;
    let kind = io.FsKind.Io;
    while (active) {
        epoch {
            match (io.read_file_chunk(input, 2)) {
                case io.ReadOutcome.Data(bytes): {
                    match (io.write_output_chunk(output, bytes)) {
                        case Result.Ok(written): { assert(written); count += len(bytes); }
                        case Result.Err(problem): {
                            failed = true; active = false;
                            operation = io.FsOperation.Write; kind = problem;
                        }
                    }
                }
                case io.ReadOutcome.End: { active = false; }
                case io.ReadOutcome.Failed(problem): {
                    failed = true; active = false;
                    operation = io.FsOperation.Read; kind = problem;
                }
            }
        }
    }
    if (failed) {
        let path = src;
        if (operation == io.FsOperation.Write) { path = dst; }
        return Result<int,io.FsError>.Err(io.FsError { operation, kind, path });
    }
    match (io.commit_output(output)) {
        case Result.Ok(committed): { assert(committed); }
        case Result.Err(problem): {
            return Result<int,io.FsError>.Err(io.FsError { io.FsOperation.Commit, problem, dst });
        }
    }
    return Result<int,io.FsError>.Ok(count);
}

func abandon(path: string): Result<int,io.FsError> {
    let output = io.begin_atomic_output(path)?;
    defer io.discard_output_on_exit(output);
    match (io.write_output_chunk(output, "must not replace old file")) {
        case Result.Ok(written): { assert(written); }
        case Result.Err(problem): {
            return Result<int,io.FsError>.Err(io.FsError { io.FsOperation.Write, problem, path });
        }
    }
    return Result<int,io.FsError>.Ok(1);
}

func scan(path: string): Result<int,io.FsError> {
    let directory = io.open_directory_input(path, 8)?;
    defer io.close_directory_input_on_exit(directory);
    match (io.read_directory_entry(directory)) {
        case io.ReadOutcome.Data(name): { print name; }
        case io.ReadOutcome.End: { exit(4); }
        case io.ReadOutcome.Failed(kind): { exit(5); }
    }
    return Result<int,io.FsError>.Ok(1);
}

match (copy("input.bin", "output.bin")) {
    case Result.Ok(count): { print count; }
    case Result.Err(problem): { print problem.operation, problem.kind; exit(2); }
}
match (abandon("old.bin")) {
    case Result.Ok(count): { assert(count == 1); }
    case Result.Err(problem): { print problem.operation, problem.kind; exit(3); }
}
match (scan("folder")) {
    case Result.Ok(count): { assert(count == 1); }
    case Result.Err(problem): { print problem.operation, problem.kind; exit(6); }
}
'''

MIXED = '''
import "std:io" as io;
let wrong = io.InputDirectory { 17 };
let result = io.read_file_chunk(wrong, 2);
'''


def setup_source(tmp_path, text):
    (tmp_path / "main.aev").write_text(text, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")


def test_typed_stream_copy_and_atomic_discard(tmp_path):
    setup_source(tmp_path, SOURCE)
    data = b"A\x00B\r\n\xff"
    (tmp_path / "input.bin").write_bytes(data)
    (tmp_path / "old.bin").write_bytes(b"old")
    (tmp_path / "folder").mkdir()
    (tmp_path / "folder" / "only.txt").touch()
    run = subprocess.run([CLI, "run"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    assert run.stdout == b"6\nonly.txt\n"
    assert (tmp_path / "output.bin").read_bytes() == data
    assert (tmp_path / "old.bin").read_bytes() == b"old"


def test_typed_streams_reject_wrong_handle_kind(tmp_path):
    setup_source(tmp_path, MIXED)
    run = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode != 0
    assert b"argument type mismatch" in run.stderr
