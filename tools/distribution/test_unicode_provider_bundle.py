"""Unicode ships as a checksummed part of core, never as host LLVM or a download."""
from pathlib import Path
import shutil
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase

from build_bundle import (
    LLVM_COMPONENT_PATHS, UNICODE_ARCHIVE, UNICODE_NOTICE, UNICODE_PROVENANCE,
    digest, emit_split_packages, stage_unicode_provider,
)

ROOT = Path(__file__).resolve().parents[2]


class UnicodePayload(TestCase):
    def test_hashes_include_archive_and_notices_and_split_goes_to_core(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            vendor = ROOT / "backend" / "vendor" / "utf8proc"
            source = root / "libaevix-unicode.a"
            # Small ordinary-archive stand-in; native-link CI exercises the real archive.
            source.write_bytes(b"!<arch>\nexample fixture")
            stage = root / "stage"
            for rel in LLVM_COMPONENT_PATHS:
                directory = stage / rel
                directory.mkdir(parents=True)
                (directory / "dummy").write_bytes(b"synthetic LLVM")
            manifest = stage_unicode_provider(vendor, source, stage)
            self.assertEqual(manifest["unicode_version"], "17.0.0")
            for path in (UNICODE_ARCHIVE, UNICODE_NOTICE, UNICODE_PROVENANCE):
                self.assertEqual(manifest["files"][path.as_posix()], digest(stage / path))
            split = root / "split"
            index = emit_split_packages(stage, split, "0.18.0", "darwin-arm64", "ab" * 32)
            core = split / index["core"]["asset"]
            llvm = split / index["llvm"]["asset"]
            self.assertEqual(index["core"]["sha256"], digest(core))
            self.assertEqual(index["llvm"]["sha256"], digest(llvm))
            with tarfile.open(core) as files, tarfile.open(llvm) as others:
                core_names = set(files.getnames())
                llvm_names = set(others.getnames())
                for path in (UNICODE_ARCHIVE, UNICODE_NOTICE, UNICODE_PROVENANCE):
                    self.assertIn(path.as_posix(), core_names)
                    self.assertNotIn(path.as_posix(), llvm_names)

    def test_modified_vendor_source_fails_before_staging(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            vendor = root / "vendor"
            shutil.copytree(ROOT / "backend" / "vendor" / "utf8proc", vendor)
            with (vendor / "utf8proc.c").open("ab") as file:
                file.write(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch: utf8proc.c"):
                stage_unicode_provider(vendor, root / "unused", root / "stage")
            self.assertFalse((root / "stage").exists())
