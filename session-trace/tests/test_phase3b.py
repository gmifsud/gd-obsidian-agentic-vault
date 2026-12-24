"""Synthetic cross-provider workflow with unrelated, copied and negated evidence."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from session_trace import discovery, investigate, query, store, web

DESCRIPTION = ("Compare ISL-Backend branches and see if a change between ISL and QWK "
               "is shared, slice and fork the change, review quality before pushing to QWK")
FIRST = ("Compare ISL-Backend branches and QWK. Shared change? Slice and port PAY-123, "
         "review before pushing. Do not push. Check src/Billing.cs and CS1055. <b>example</b>")
SECOND = "QWK ISL Backend slice for PAY-123. Review the port before push. Commit ab12cd34."


class WorkflowCase(unittest.TestCase):
    def setUp(self):
        discovery.LOCAL.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=discovery.LOCAL)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "sample.sqlite3"
        self.db = store.connect(self.path, True)
        self.addCleanup(self.db.close)
        for provider in store.ADAPTERS:
            (self.root / provider).mkdir()
        self.claude("primary", [FIRST, "QWK review found an issue. Push still pending."])
        self.claude("handoff", [SECOND])
        self.claude("unrelated", ["Backend maintenance window."])
        self.claude("query", ["Find all sessions where we did this. " + DESCRIPTION])
        self.codex("other", "ISL and QWK share src/Billing.cs. CS1055 in checkout.")
        self.codex("commit", "Check ab12cd34 in another checkout.")
        self.codex("echo", "The deployment was cancelled.")
        self.sync()

    def sync(self):
        files, _ = discovery.inventory([(p, self.root / p) for p in store.ADAPTERS], self.path)
        store.sync(self.db, "test", files, {self.root / p: "same" for p in store.ADAPTERS})

    def claude(self, name, messages):
        rows = [dict(type="user", sessionId=name, cwd=str(self.root / "claude"),
                     timestamp="2026-12-05T10:00:00Z", message=dict(content=m)) for m in messages]
        (self.root / "claude" / (name + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def codex(self, name, text, fork=None):
        rows = [dict(type="session_meta", payload=dict(id=name, cwd=str(self.root / "codex"),
                                                       forked_from_id=fork)),
                dict(type="response_item", payload=dict(type="message", role="assistant",
                     content=[dict(type="output_text", text=text)]))]
        (self.root / "codex" / (name + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def test_isl_qwk_workflow(self):
        rows = investigate.workflow(self.db, DESCRIPTION)
        self.assertEqual([x["native"] for x in rows[:2]], ["primary", "handoff"])
        self.assertNotIn("query", [x["native"] for x in rows])
        self.assertEqual(rows, investigate.workflow(self.db, DESCRIPTION))
        self.assertIn("Push", rows[0]["stages"])
        self.assertIn("Shared scope", rows[1]["gaps"])
        self.assertEqual([x["role"] for x in rows[0]["evidence"]], ["user", "user"])
        self.assertEqual(rows[0]["basis"], "inferred")
        for hit in rows:
            for event in hit["evidence"]:
                self.assertEqual(query.trace(self.db, event["ref"], 0, 0)[0]["session"], hit["session"])
        page = web.api(self.db, "/api/search", dict(mode="workflow", q=DESCRIPTION, provider="claude"))
        self.assertEqual(page["rows"], rows[:2])
        self.assertEqual(investigate.workflow(self.db, DESCRIPTION, offset=1, limit=1), rows[1:2])

    def test_related_and_lineage_are_distinct(self):
        self.codex("copy", FIRST, "absent")
        self.codex("child", "PAY-123", "copy")
        self.sync()
        ref = next(x["ref"] for x in query.search(self.db, "PAY-123") if x["native"] == "copy")
        edges, rows = investigate.related(self.db, ref)
        self.assertEqual({e["basis"] for e in edges}, {"observed", "unavailable"})
        self.assertEqual(rows[0]["native"], "primary")
        self.assertFalse(any(x["native"] in {"copy", "unrelated", "echo"} for x in rows))
        reasons = {e["type"] for e in rows[0]["reasons"]}
        self.assertTrue({"ticket", "file", "error", "text", "repository"} <= reasons)
        for hit in rows:
            self.assertEqual(hit["basis"], "inferred")
            for evidence in hit["reasons"]:
                self.assertEqual(evidence["source_ref"], ref)
                self.assertEqual(query.trace(self.db, evidence["target_ref"], 0, 0)[0]["session"], hit["session"])
        handoff = next(x for x in rows if x["native"] == "handoff")
        self.assertNotEqual(handoff["worktree"], query.trace(self.db, ref, 0, 0)[0]["worktree"])
        result = web.api(self.db, "/api/related", {"ref": handoff["ref"]})
        self.assertTrue(any(r["type"] == "commit" for x in result["results"] for r in x["reasons"]))
        self.assertEqual(investigate.related(self.db, "0" * 64), ([], []))

    def test_cli_json_and_empty(self):
        def run(*args):
            p = subprocess.run([sys.executable, "-m", "session_trace", *args, "--json"],
                               capture_output=True, text=True, encoding="utf-8",
                               env=dict(os.environ, SESSION_TRACE_DB=str(self.path)))
            self.assertEqual(p.returncode, 0)
            return json.loads(p.stdout)
        self.assertEqual(run("workflow", "nonexistentword")["message"], query.EMPTY)
        hit, = run("workflow", DESCRIPTION, "--limit", "1")["results"]
        data = run("related", hit["ref"])
        self.assertIn("lineage", data)
        self.assertEqual(data["results"][0]["native"], "handoff")
        self.assertIn("validation", web.api(self.db, "/api/search", dict(mode="workflow", q="push review")))

    def test_changed_sources_do_not_supply_evidence(self):
        with self.db:
            self.db.execute("UPDATE source SET state='changed' WHERE provider='claude'")
        self.assertFalse(investigate.workflow(self.db, DESCRIPTION, provider="claude"))
        ref = query.search(self.db, "CS1055")[0]["ref"]
        self.assertFalse(investigate.related(self.db, ref)[1])
