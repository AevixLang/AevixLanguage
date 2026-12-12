"""Regression tests for portable binary package assembly."""
import hashlib
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory

from build_bundle import (
    TLS_ARCHIVES, TLS_INSTALL, TLS_NOTICE, digest as bundle_digest, elf_dep,
    source_commit, stage_tls_provider,
)
from render_release import digest as launcher_digest


class ElfDependencies(TestCase):
    def test_dependency_free_elf(self):
        with patch("build_bundle.output", side_effect=["statically linked", ""]):
            self.assertEqual(list(elf_dep(Path("/lib/libicudata.so"))), [])

    def test_still_rejects_unresolved_dependencies(self):
        with patch("build_bundle.output", return_value="libmissing.so => not found"):
            with self.assertRaisesRegex(RuntimeError, "cannot resolve libmissing"):
                list(elf_dep(Path("/lib/libloaded.so")))
        with patch("build_bundle.output", side_effect=["statically linked", "libmissing.so"]):
            with self.assertRaisesRegex(RuntimeError, "did not resolve"):
                list(elf_dep(Path("/lib/libloaded.so")))


class SourceCommit(TestCase):
    def test_export_requires_full_commit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "verified Git source archive"):
                source_commit(root, None)
            with self.assertRaisesRegex(ValueError, "full lowercase"):
                source_commit(root, "bad123")
            self.assertEqual(source_commit(root, "e" * 40), "e" * 40)

    def test_checkout_rejects_conflicting_commit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").touch()
            with patch("build_bundle.output", return_value="d" * 40):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    source_commit(root, "e" * 40)
                self.assertEqual(source_commit(root, None), "d" * 40)


class ArchiveDigests(TestCase):
    def test_hashes_empty_and_multichunk_files(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive"
            for data in (b"", bytes(range(256)) * 8193 + b"\x00last"):
                archive.write_bytes(data)
                expected = hashlib.sha256(data).hexdigest()
                self.assertEqual(bundle_digest(archive), expected)
                self.assertEqual(launcher_digest(archive), expected)

class TLSPayload(TestCase):
    def test_feature_is_absent_when_not_configured(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            self.assertIsNone(stage_tls_provider(root / "absent", root / "stage", "", "", None))
            self.assertFalse((root / "stage").exists())
            with self.assertRaisesRegex(ValueError, "provider staging directory"):
                stage_tls_provider(root / "absent", root / "stage", "3.5.0", "ab" * 32, None)

    def test_explicit_notice_provenance_and_exact_archive_inventory(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            source, stage = root / "source", root / "stage"
            source.mkdir()
            notice = root / "LICENSE.txt"
            notice.write_bytes(b"fixture public notice")
            for name in TLS_ARCHIVES:
                (source / name).write_bytes(b"!<arch>\n" + name.encode())
            with self.assertRaisesRegex(ValueError, "requires --openssl-version"):
                stage_tls_provider(source, stage, "3.5.0", "", notice)
            (source / "unexpected.so").touch()
            with self.assertRaisesRegex(ValueError, "exactly"):
                stage_tls_provider(source, stage, "3.5.0", "ab" * 32, notice)
            (source / "unexpected.so").unlink()
            (source / TLS_ARCHIVES[0]).write_bytes(b"!<thin>\nunsafe")
            with self.assertRaisesRegex(ValueError, "ordinary static archive"):
                stage_tls_provider(source, stage, "3.5.0", "ab" * 32, notice)
            (source / TLS_ARCHIVES[0]).write_bytes(b"!<arch>\nfixture")
            payload = stage_tls_provider(source, stage, "3.5.0", "ab" * 32, notice)
            self.assertEqual(payload["openssl_version"], "3.5.0")
            self.assertEqual(payload["source_sha256"], "ab" * 32)
            expected = {(TLS_INSTALL / name).as_posix() for name in TLS_ARCHIVES} | {TLS_NOTICE.as_posix()}
            self.assertEqual(set(payload["files"]), expected)
            self.assertEqual(payload["files"], {p: bundle_digest(stage / p) for p in expected})
