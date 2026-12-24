import json
import unittest

import test_phase3b
from session_trace import automatic, brief, followups


class AutomaticTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_phase3b.WorkflowCase("test_isl_qwk_workflow")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.db = self.fixture.db
        self.path = self.fixture.path
        self.start = self.add("initial", 6, "Investigate invoice imports. Pending: Repair invoice parser INV-307.")
        self.data = dict(track="Invoices", refs=self.start)

    def add(self, name, day, text, role="user"):
        row = dict(type=role, sessionId=name, cwd=str(self.fixture.root / "claude"),
                   timestamp=f"2026-12-{day:02d}T12:00:00Z", message=dict(content=text))
        (self.fixture.root / "claude" / (name + ".jsonl")).write_text(json.dumps(row)+"\n", encoding="utf-8")
        self.fixture.sync()
        return self.db.execute("SELECT ref FROM event JOIN session ON session.key=event.session "
                               "WHERE native=?", (name,)).fetchone()[0]

    def read(self):
        return brief.read(self.db, self.path, "Invoices")

    def test_generate_and_refresh_after_sync(self):
        for _ in range(2):
            automatic.generate(self.db, self.path, self.data)
        self.assertEqual(len(self.read()["findings"]), 1)
        self.assertEqual(self.read()["case"]["objective"], "Investigate invoice imports.")
        before = brief.version(self.path)
        self.add("old", 5, "Fixed invoice parser INV-307.")
        self.add("other", 7, "Fixed invoice styling.")
        self.add("negative", 8, "Was the invoice parser INV-307 fixed?")
        self.assertIsNone(self.read()["findings"][0]["update"])
        ref = self.add("fix", 9, "Fixed invoice parser INV-307, 10 passed and 0 failed.", "assistant")
        self.assertNotEqual(before, brief.version(self.path))
        item = self.read()["findings"][0]
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["update"]["ref"], ref)
        self.assertEqual(item["update"]["status"], "Reported resolved")
        self.add("regression", 10, "Invoice parser INV-307 failed again.")
        self.assertEqual(self.read()["findings"][0]["update"]["status"], "Reported open")
        followups.handle(self.db, self.path, dict(id=str(item["id"]), revision="1",
                         status="resolved", note="Reviewed", evidence=ref), True)
        self.assertEqual(self.read()["findings"][0]["status"], "resolved")

    def test_different_cases_and_unavailable_sources(self):
        automatic.generate(self.db, self.path, self.data)
        other = self.add("notes", 8, "Decide on replacements. Build passed.")
        with self.assertRaises(followups.Conflict):
            automatic.generate(self.db, self.path, dict(track="Invoices", refs=other))
        automatic.generate(self.db, self.path, dict(track="Planning", refs=other))
        result = brief.read(self.db, self.path, "Planning")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["case"]["quality"], "Build passed.")
        self.assertEqual(result["tracks"], ["Invoices", "Planning"])
        self.db.execute("UPDATE source SET state='changed'")
        self.assertFalse(self.read()["findings"][0]["available"])
        with self.assertRaises(ValueError):
            automatic.generate(self.db, self.path, dict(track="Missing", refs=other))

    def test_manual_track_has_automatic_brief(self):
        followups.handle(self.db, self.path, dict(track="Invoices", title="Investigate parser",
            terms="parser", origin=self.start, note="Look for errors"), True)
        self.assertTrue(self.read()["case"]["generated"])
