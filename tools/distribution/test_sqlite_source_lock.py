"""Reject wrong SQLite input before extracting or compiling anything."""

import hashlib
from pathlib import Path
import runpy
import zipfile

from tempfile import TemporaryDirectory
import unittest

MODULE = runpy.run_path(str(Path(__file__).with_name("build_locked_sqlite.py")))


class SQLiteSourceLockTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.tmp_path = Path(work.name)

    def test_published_sqlite_lock_is_well_formed(self):
        lock = MODULE["source_lock"]()
        assert lock["archive"] == "sqlite-amalgamation-3550000.zip"
        assert len(lock["archive_sha3_256"]) == len(lock["amalgamation_sha3_256"]) == 64


    def test_wrong_archive_is_rejected_before_zip_read(self):
        tmp_path = self.tmp_path
        path = tmp_path / "wrong.zip"
        path.write_bytes(b"not the expected ZIP")
        with self.assertRaisesRegex(ValueError, "committed SHA3-256 pin"):
            MODULE["pinned_sources"](path, MODULE["source_lock"]())


    def test_archive_and_source_are_both_checked(self):
        tmp_path = self.tmp_path
        lock = MODULE["source_lock"]()
        path = tmp_path / lock["archive"]
        c = b"/* illustrative SQLite test source */\n"
        h = (f'#define SQLITE_VERSION "{lock["version"]}"\n'
             f'#define SQLITE_SOURCE_ID "{lock["source_id"]}"\n').encode()
        root = path.stem
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(f"{root}/sqlite3.c", c)
            archive.writestr(f"{root}/sqlite3.h", h)
        lock["archive_sha3_256"] = hashlib.sha3_256(path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "amalgamation"):
            MODULE["pinned_sources"](path, lock)
        lock["amalgamation_sha3_256"] = hashlib.sha3_256(c).hexdigest()
        assert MODULE["pinned_sources"](path, lock) == (c, h)
