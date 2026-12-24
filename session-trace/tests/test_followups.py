import json
import unittest

import test_phase3b
from session_trace import brief, followups


class FollowupTests(unittest.TestCase):
    def setUp(self):
        fixture = test_phase3b.WorkflowCase("test_isl_qwk_workflow")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.db = fixture.db
        self.path = fixture.path
        refs = {r[0]: r[1] for r in self.db.execute(
            "SELECT native,ref FROM session JOIN event ON session.key=event.session ORDER BY byte")}
        self.origin = refs["primary"]
        self.later = refs["handoff"]
        self.db.execute("UPDATE event SET timestamp='2026-12-06T00:00:00.000000+00:00' WHERE ref=?",
                        (self.later,))
        self.db.commit()
        self.create = dict(track="Example", origin=self.origin, terms="QWK, ab12cd34",
                           title="Verify push", note="Check the published tip")
        self.save(**self.create)

    def save(self, **data):
        return followups.handle(self.db, self.path, data, True)

    def read(self):
        return followups.handle(self.db, self.path, {})["items"][0]

    def test_brief_tracks_latest_decisions_without_transcripts(self):
        config = self.path.with_name(self.path.name + ".brief.json")
        self.assertTrue(brief.read(self.db, self.path)["case"]["generated"])
        config.write_text(json.dumps(dict(track="Example", timeline=[
            dict(ref=self.origin), dict(ref="0" * 64)])), encoding="utf-8")
        self.save(**dict(self.create, track="Other"))
        self.save(id="1", revision="1", status="resolved", note="Published", evidence=self.later)
        snapshot = brief.read(self.db, self.path)
        self.assertEqual(len(snapshot["findings"]), 1)
        self.assertEqual(snapshot["findings"][0]["status"], "resolved")
        self.assertNotIn("hits", snapshot["findings"][0])
        self.assertEqual(snapshot["case"]["timeline"], [{"ref": self.origin}, {"ref": None}])
        self.save(id="1", revision="2", status="pending", note="Check again")
        self.assertEqual(brief.read(self.db, self.path)["findings"][0]["note"], "Check again")

    def test_strictly_later_and_reviewed(self):
        item = self.read()
        self.assertEqual([x["ref"] for x in item["hits"]], [self.later])
        self.assertEqual(item["history"][0]["status"], "pending")
        with self.assertRaises(followups.Conflict):
            self.save(**self.create)
        change = dict(id="1", revision="1", status="resolved", note="Checked")
        for ref in ("", self.origin, "a" * 64):
            with self.assertRaises(ValueError):
                self.save(**change, evidence=ref)
        self.save(**change, evidence=self.later)
        with self.assertRaises(followups.Conflict):
            self.save(**change, evidence=self.later)
        self.save(id="1", revision="2", status="pending", note="Regressed")
        self.assertEqual([d["status"] for d in self.read()["history"]],
                         ["pending", "resolved", "pending"])

    def test_missing_evidence_and_isolation(self):
        self.save(id="1", revision="1", status="confirmed", note="Checked", evidence=self.later)
        self.db.execute("UPDATE source SET state='changed'")
        item = self.read()
        self.assertIsNone(item["start"])
        self.assertIsNone(item["history"][0]["citation"])
        self.assertEqual(item["hits"], [])
        self.assertEqual(followups.handle(self.db, self.path.with_name("other.db"), {})["items"], [])

    def test_same_session_and_equal_time_excluded(self):
        self.db.execute("UPDATE event SET timestamp='2026-12-05T10:00:00.000000+00:00' WHERE ref=?",
                        (self.later,))
        self.db.execute("UPDATE event SET timestamp='2026-12-07T10:00:00.000000+00:00' "
                        "WHERE session=(SELECT session FROM event WHERE ref=?) AND ref<>?",
                        (self.origin, self.origin))
        self.assertEqual(self.read()["hits"], [])
        with self.assertRaises(ValueError):
            self.save(id="1", revision="1", status="resolved", note="Copied", evidence=self.later)
