"""Fingerprint the CI-provided archives, headers and matching public notice."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from toolchain_lock import changed_fields, openssl_fingerprint


class OpenSSLReleaseLock(TestCase):
    def test_detects_archive_header_and_notice_changes(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            include = root / "include" / "openssl"
            include.mkdir(parents=True)
            lib = root / "lib"
            lib.mkdir()
            for name in ("libssl.a", "libcrypto.a"):
                (lib / name).write_bytes(b"!<arch>\nexample")
            version = include / "opensslv.h"
            version.write_text(
                "# define OPENSSL_VERSION_MAJOR 3\n# define OPENSSL_VERSION_MINOR 5\n"
                "# define OPENSSL_VERSION_PATCH 10\n"
            )
            notice = root / "OpenSSL.txt"
            notice.write_text("test upstream public notice")
            pin = Path(__file__).with_name("openssl-source.lock.json")
            before = openssl_fingerprint(root, pin, notice)
            (lib / "libssl.a").write_bytes(b"!<arch>\nchanged")
            (include / "ssl.h").write_text("different compatible header\n")
            notice.write_text("changed public notice")
            after = openssl_fingerprint(root, pin, notice)
            self.assertEqual(list(changed_fields(before, after)),
                             ["headers.ssl.h", "notice_sha256", "static_archives.libssl.a"])
            (lib / "libssl.a").write_bytes(b"!<thin>\nchanged")
            with self.assertRaisesRegex(ValueError, "ordinary static"):
                openssl_fingerprint(root, pin, notice)
            version.write_text(version.read_text().replace("PATCH 10", "PATCH 9"))
            with self.assertRaisesRegex(ValueError, "headers do not match"):
                openssl_fingerprint(root, pin, notice)
