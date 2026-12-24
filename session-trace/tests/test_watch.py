import json
from unittest.mock import patch
import unittest

import test_automatic
from session_trace import automatic, brief, followups, story, watch


class LiveTests(unittest.TestCase):
    def setUp(self):
        case = test_automatic.AutomaticTests("test_generate_and_refresh_after_sync")
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.case = case
        automatic.generate(case.db, case.path, case.data)
        self.folder = case.fixture.root / "claude"
        self.worker = watch.SessionWatch(case.path, "test", [("claude", self.folder)])
        self.worker.scan()

    def write(self, name, text, day=10):
        row = dict(type="user", sessionId=name, cwd=str(self.folder),
                   timestamp=f"2026-12-{day}T12:00:00Z", message=dict(content=text))
        (self.folder / (name+".jsonl")).write_text(json.dumps(row)+"\n", encoding="utf-8")

    def test_idle_change_and_reversal(self):
        with patch.object(watch.store, "sync") as sync:
            self.assertEqual(self.worker.scan(),0)
            sync.assert_not_called()
        self.write("later","Fixed invoice parser INV-307.")
        self.assertEqual(self.worker.scan(),1)
        result = self.case.read()
        item = result["findings"][0]
        self.assertEqual(item["status"],"pending")
        self.assertEqual(item["update"]["status"],"Reported resolved")
        result["case"]["generated"] = False
        self.assertIn("latest",story.packet(result))
        self.write("reversal","Invoice parser INV-307 failed again.",11)
        self.worker.scan()
        self.assertEqual(self.case.read()["findings"][0]["update"]["status"],"Reported open")
        self.assertEqual(self.worker.scan(),0)

    def test_review_supersedes_previous_report(self):
        self.write("later","Fixed invoice parser INV-307.")
        self.worker.scan()
        item = self.case.read()["findings"][0]
        followups.handle(self.case.db,self.case.path,dict(id=str(item["id"]),revision="1",
            status="resolved",note="Confirmed",evidence=item["update"]["ref"]),True)
        result = self.case.read()
        self.assertIsNone(result["findings"][0]["update"])
        self.assertIn("Reviewed resolved",story.packet(result)["latest"][0][0])

    def test_retry_and_incomplete_record(self):
        path = self.folder/"new.jsonl"
        path.write_text('{"type":"user"',encoding="utf-8")
        with patch.object(watch.store, "sync",side_effect=OSError):
            with self.assertRaises(OSError):
                self.worker.scan()
        self.assertEqual(self.worker.scan(),0)
        self.write("new","Invoice parser INV-307 fixed.")
        self.assertEqual(self.worker.scan(),1)
        self.assertEqual(self.case.read()["findings"][0]["update"]["status"],"Reported resolved")

    def test_watch_needs_explicit_inputs(self):
        with self.assertRaises(ValueError):
            watch.SessionWatch(self.case.path,"test",[])
        with self.assertRaises(ValueError):
            watch.SessionWatch(self.case.path,"test",[("claude",self.case.path.parent)])

    def test_publication_requires_evidence_about_the_correct_component(self):
        start = followups.anchor(self.case.db,self.case.start)
        item = dict(title="Publish the P3 AutoLine port",terms="AutoLine,AutoLineModule",status="pending")
        for day,text in enumerate([
            "The local draft distinguishes Eyesel changes pushed to ES03 from AutoLine work that stayed local.",
            "Eyesel was pushed and AutoLine was tested.",
            "The AutoLine tests passed.",
            "Has AutoLine been pushed?",
        ],10):
            self.write(str(day),text,day)
        self.worker.scan()
        self.assertIsNone(automatic.update(self.case.db,item,start))
        self.write("publish","AutoLine was pushed to QWK.",14)
        self.worker.scan()
        self.assertEqual(automatic.update(self.case.db,item,start)["status"],"Reported resolved")
