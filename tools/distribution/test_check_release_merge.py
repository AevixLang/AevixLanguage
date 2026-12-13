"""A release must retain the exact reviewed development history."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

CHECK = Path(__file__).with_name("check_release_merge.sh").resolve()
IDENTITY = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Fixture",
    "GIT_COMMITTER_NAME": "Fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.test",
    "GIT_COMMITTER_EMAIL": "fixture@example.test",
}


class ReleaseMergeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.cwd = work.name
        self.git("init", "--quiet")
        self.tree = self.git("mktree")
        self.main = self.commit("main")
        self.dev = self.commit("dev", self.main)
        self.other = self.commit("other", self.main)

    def git(self, *args, data=""):
        return subprocess.run(
            ["git", *args], input=data, text=True, capture_output=True,
            check=True, cwd=self.cwd, env=IDENTITY,
        ).stdout.strip()

    def commit(self, text, *parents):
        return self.git(
            "commit-tree", self.tree, *(a for parent in parents for a in ("-p", parent)),
            data=text,
        )

    def check(self, candidate):
        return subprocess.run(
            [str(CHECK), candidate, self.main, self.dev], cwd=self.cwd,
            capture_output=True, text=True, env=IDENTITY,
        )

    def test_accepts_exact_ordered_merge(self):
        candidate = self.commit("release", self.main, self.dev)
        run = self.check(candidate)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(candidate, run.stdout)

    def test_rejects_squash_reversed_extra_and_wrong_dev_parent(self):
        for parents in (
            (self.main,), (self.dev, self.main), (self.main, self.dev, self.other),
            (self.main, self.other),
        ):
            with self.subTest(parents=parents):
                run = self.check(self.commit("not the approved merge", *parents))
                self.assertEqual(run.returncode, 1, (run.stdout, run.stderr))
                self.assertIn("reviewed dev", run.stderr)


if __name__ == "__main__":
    unittest.main()
