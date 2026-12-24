"""Exercise pinned, independent histories without a network or developer Git config."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from session_trace import discovery, git_evidence as evidence


class GitEvidenceCase(unittest.TestCase):
    def setUp(self):
        discovery.LOCAL.mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(dir=discovery.LOCAL)
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name).resolve()
        env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                         GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                         GIT_AUTHOR_EMAIL="a@example.invalid", GIT_COMMITTER_EMAIL="a@example.invalid")
        env.start()
        self.addCleanup(env.stop)
        self.git("init", "--quiet")
        self.base = self.git("commit-tree", self.git("write-tree"), "-m", "root")
        (self.repo / "one file").write_bytes(b"sample\n")
        self.git("add", "one file")
        self.tree = self.git("write-tree")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args]).decode().strip()

    def test_patch_equivalence_and_ancestry(self):
        a, b = [self.git("commit-tree", self.tree, "-p", self.base, "-m", name)
                for name in ("source", "port")]
        self.assertNotEqual(a, b)
        self.assertEqual(evidence.patches(self.repo, self.base, a)[a],
                         evidence.patches(self.repo, self.base, b)[b])
        with self.assertRaises(subprocess.CalledProcessError):
            evidence.patches(self.repo, a, b)
        ref = "refs/remotes/origin/feature"
        self.git("update-ref", "--create-reflog", "-m", "fetch", ref, self.base)
        self.git("update-ref", "-m", "update by push", ref, a)
        self.assertEqual([x for x, _ in evidence.pushes(self.repo, ref)], [a])

    def test_tree_states(self):
        tip = self.git("commit-tree", self.tree, "-m", "fixture")
        src = evidence.blobs(self.repo, tip)
        self.assertIn("one file", src)
        dst = dict(src, extra="1", changed="2")
        src.update(missing="3", changed="4")
        states = dict(evidence.compare_paths([*src, "extra", "unknown"], src, dst))
        self.assertEqual(states, {"one file": "identical", "extra": "destination only",
                                  "changed": "different", "missing": "source only",
                                  "unknown": "absent on both"})
