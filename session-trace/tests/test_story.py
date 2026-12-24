import json
import unittest
from unittest.mock import patch

from session_trace import story


def example():
    return dict(case=dict(track="Imports", generated=True, objective="Excluded summary",
                          timeline=[dict(date="2026-12-01", title="Reported progress",
                          text="Invoice parser fixed. token=redactme", ref="local-only-ref")]),
                findings=[])


class StoryTests(unittest.TestCase):
    def setUp(self):
        story.infer.cache_clear()
        self.addCleanup(story.infer.cache_clear)

    def test_only_selected_evidence_cached_by_model_and_content(self):
        calls = []
        def local(method, route, payload=None):
            if route == "/api/tags":
                return {"models":[dict(name=story.MODEL,digest="test")]}
            self.assertEqual((method,route),("POST","/api/chat"))
            calls.append(json.dumps(payload))
            return dict(done_reason="stop", model=story.MODEL,
                        message=dict(content=json.dumps(dict(answer="The team reported a parser fix."))))
        data = example()
        with patch.object(story,"local",local):
            result = story.tell(data)
            self.assertEqual(result["sections"]["delivery"]["sources"],[dict(ref="local-only-ref")])
            self.assertEqual(story.tell(data),result)
            self.assertEqual(len(calls),1)
            for unwanted in ("local-only-ref","Excluded summary","redactme"):
                self.assertNotIn(unwanted,calls[0])
            data["case"]["timeline"][0]["text"]="The parser failed again."
            story.tell(data)
            self.assertEqual(len(calls),2)

    def test_absence_and_refusal_to_download(self):
        with patch.object(story,"local",return_value=dict(models=[])) as local:
            self.assertEqual(story.tell(example()),dict(error="missing"))
            local.assert_called_once_with("GET","/api/tags")
        with patch.object(story,"local",side_effect=TimeoutError):
            self.assertEqual(story.tell(example()),dict(error="offline"))
        data = example()
        data["case"]["timeline"][0]["ref"]=None
        self.assertEqual(story.tell(data),dict(error="insufficient"))

    def test_invented_counts_and_markup_are_rejected(self):
        for text in ["All 500 tests passed.", "<script>bad</script>.", "Released to production.",
                     "Go to https://example.com.", "Our task is to write a JSON object."]:
            with self.assertRaises(ValueError):
                story.validate(text,"There were 25 tests.")
        self.assertEqual(story.validate("25 tests ran.","25 tests ran."),"25 tests ran.")

    def test_loopback_only_and_no_redirects(self):
        with patch.object(story,"HTTPConnection") as conn:
            conn.return_value.getresponse.return_value.status=302
            with self.assertRaises(ValueError):
                story.local("GET","/api/tags")
            conn.assert_called_once_with("127.0.0.1",11434,timeout=60)
            self.assertEqual(conn.return_value.request.call_count,1)
