"""Opt-in build fetch materializes an exact Git dependency before compiling."""

import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SUFFIX = ".exe" if os.name == "nt" else ""
CLI = Path(os.environ.get("AEVIX_TEST_NATIVE_CLI", ROOT / f"aevix{SUFFIX}"))


def test_build_fetch_restores_only_verified_locked_sources(tmp_path):
    repo = tmp_path / "package-repo"
    app = tmp_path / "app"
    nested = app / "nested"
    for folder in (repo, app, nested):
        folder.mkdir()
    env = os.environ.copy()
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", AEVIX_CACHE_DIR=str(tmp_path / "seed-cache"))

    def command(cwd, executable, *args, succeeds=True):
        result = subprocess.run(
            [str(executable), *map(str, args)], cwd=cwd, env=env,
            text=True, capture_output=True, timeout=60, encoding="utf-8",
        )
        assert (result.returncode == 0) == succeeds, result.stdout + result.stderr
        return result

    def git(*args):
        return command(repo, "git", *args)

    def cli(*args, succeeds=True):
        return command(nested, CLI, *args, succeeds=succeeds)

    (repo / "aevix.toml").write_text(
        '[package]\nname = "numbers"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    library = repo / "lib.aev"
    library.write_text("pub func answer(): int { return 42; }\n", encoding="utf-8")
    git("init", "--quiet")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.com")
    git("add", "aevix.toml", "lib.aev")
    git("commit", "--quiet", "-m", "locked source")
    git("tag", "v1.0.0")
    manifest = app / "aevix.toml"
    manifest.write_text('[package]\nname = "consumer"\nversion = "0.1.0"\n', encoding="utf-8")
    (app / "main.aev").write_text('import "numbers:lib" as n;\nprint n.answer();\n', encoding="utf-8")
    lock = app / "aevix.lock"
    dest = app / "lib" / "numbers"
    result = cli("build", "--fetch", succeeds=False)
    assert "cannot read aevix.lock" in result.stderr
    assert not lock.exists()
    assert not dest.exists()
    cli("pkg", "add", "numbers", "--git", repo.as_uri(), "--rev", "v1.0.0")
    manifest_bytes, lock_bytes = manifest.read_bytes(), lock.read_bytes()
    shutil.rmtree(app / "lib")
    env["AEVIX_CACHE_DIR"] = str(tmp_path / "fresh-cache")
    library.write_text("pub func answer(): int { return 99; }\n", encoding="utf-8")
    git("add", "lib.aev")
    git("commit", "--quiet", "-m", "new source")
    git("tag", "--force", "v1.0.0")

    # An ordinary build or malformed opt-in command must not fetch anything.
    cli("build", succeeds=False)
    for args in (
        ("--fetch", "../main.aev"),
        ("--fetch", "--bogus"),
        ("--fetch", "--stage", "parse"),
        ("--fetch", "--fetch"),
        ("--fetch", "-o", "aevix.lock"),
    ):
        result = cli("build", *args, succeeds=False)
        assert not dest.exists(), result.stderr
        assert not (app / ".aevix").exists()

    payload = json.loads(lock_bytes)
    del payload["dependencies"]["numbers"]["checksum"]
    lock.write_text(json.dumps(payload), encoding="utf-8")
    result = cli("build", "--fetch", succeeds=False)
    assert "missing or invalid Git checksum" in result.stderr
    assert not dest.exists()
    assert not (app / ".aevix").exists()
    lock.write_bytes(lock_bytes)

    manifest.write_text(manifest_bytes.decode().replace('name = "consumer"', 'name = "wrong"'),
                        encoding="utf-8")
    result = cli("build", "--fetch", succeeds=False)
    assert "stale aevix.lock" in result.stderr
    assert not dest.exists()
    assert not (app / ".aevix").exists()
    manifest.write_bytes(manifest_bytes)

    result = cli("build", "--fetch")
    assert result.stdout.splitlines() == [str(app.resolve() / ".aevix" / "release" / f"program{SUFFIX}")]
    assert "installed numbers (1.0.0)" in result.stderr
    assert command(app, Path(result.stdout.strip())).stdout == "42\n"
    assert manifest.read_bytes() == manifest_bytes
    assert lock.read_bytes() == lock_bytes
