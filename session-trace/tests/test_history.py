import json
import os
import unittest
from unittest.mock import patch

import test_actions
from session_trace import history


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.fx = test_actions.ActionTests()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.repo = self.fx.repo
        self.roots = [self.repo]
        self.db = self.fx.db

    def test_scoped_live_fact_and_rollback(self):
        self.fx.command("commit", "git commit -m 'ok'", f"[main {self.fx.oid[:10]}] ok")
        self.fx.fx.scanner.scan()
        fact = self.fx.search("commit")[0]["actions"]["commit"]
        data = {k: fact[k] for k in ("ref","repo","action","revision","branch")}
        row = history.fact(self.db, data, self.roots)
        self.assertEqual(row["actor"], "performed")
        self.assertEqual(history.inspect(row, self.roots)["count"], 0)
        self.assertIsNone(history.inspect(row, [self.repo/"different"]))
        for key in ("repo","action","branch","ref","revision"):
            self.assertIsNone(history.fact(self.db, {**data,key:"a"*40}, self.roots))
        with self.assertRaises(ValueError):
            history.fact(self.db, dict(data, revision="--all"), self.roots)
        with patch.dict(os.environ, SESSION_TRACE_HISTORY="0"):
            self.assertIsNone(history.fact(self.db, data, self.roots))
            self.assertTrue(self.fx.search("commit"))
        self.db.execute("UPDATE source SET state='missing'")
        self.assertIsNone(history.fact(self.db, data, self.roots))

    def test_read_only_replay_and_ref_changes(self):
        log = self.fx.replay_log()
        fact = self.fx.search("push")[0]["actions"]["push"]
        result = history.inspect(fact, self.roots)
        self.assertEqual([r["kind"] for r in result["records"]], ["Push"])
        self.assertNotIn("example.invalid", json.dumps(result))
        raw = log.read_text()
        log.write_text(raw + raw.replace(self.fx.oid,"f"*40))
        self.assertEqual(history.records(self.repo, fact, self.roots), result["records"])
        log.write_text(raw.replace("update by push","fetch origin: fast-forward"))
        self.assertEqual(history.records(self.repo, fact, self.roots)[0]["kind"], "Fetch")
        log.write_text("")
        self.assertEqual(history.inspect(fact, self.roots)["records"], [])
        self.assertEqual(self.fx.search("push")[0]["actions"]["push"]["actor"], "observed")

    def test_exact_merge_and_binary(self):
        fixture = self.fx.fixture
        git = fixture.git
        repo = fixture.repo
        (repo/"binary").write_bytes(b"a\x00b")
        git("add","binary")
        tree = git("write-tree")
        first = fixture.base
        second = git("commit-tree",tree,"-p",first,"-m","fix")
        merge = git("commit-tree",tree,"-p",first,"-p",second,"-m","merge")
        row = dict(repo=str(repo),tree=str(repo),revision=merge,branch="main",
                   timestamp="2026-12-22T13:00:00Z",action="commit")
        result = history.inspect(row,[repo])
        self.assertEqual(result["incorporated"],second)
        self.assertEqual(result["count"],2)
        self.assertEqual(result["files"][0]["path"], "one file")
        self.assertIsNone(result["files"][1]["added"])
        row["revision"] = git("commit-tree",fixture.tree,"-p",first,"-p",second,"-m","other")
        self.assertNotIn("incorporated",history.inspect(row,[repo]))
        with patch.object(history,"MAX_FILES",0):
            self.assertEqual(history.inspect(row,[repo])["files"],[])
        with patch.object(history,"MAX_BYTES",1):
            self.assertIsNone(history.inspect(row,[repo]))
