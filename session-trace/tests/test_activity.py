import json
import tempfile
import unittest
from pathlib import Path

from session_trace import discovery, store, watch, web


class RepositoryDiscovery(unittest.TestCase):
    def setUp(self):
        discovery.LOCAL.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=discovery.LOCAL)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.main = self.root / "Frontend"
        self.other = self.root / "ISL-Frontend"
        for folder in (self.main, self.other):
            (folder / ".git/objects").mkdir(parents=True)
            (folder / ".git/HEAD").touch()
        self.file = str(self.other / "app.ts")
        Path(self.file).touch()
        self.folder = self.root / "claude"
        self.folder.mkdir()
        self.codex = self.root / "codex"
        self.codex.mkdir()
        self.db = store.connect(self.root / "test.db", True)
        self.addCleanup(self.db.close)
        self.scanner = watch.SessionWatch(self.root / "test.db", "test",
            [("claude", self.folder), ("codex", self.codex)], [self.root])

    def add(self, name, content, role="user", **extra):
        with (self.folder / (name + ".jsonl")).open("a", encoding="utf-8") as f:
            print(json.dumps(dict(type=role, sessionId=name, cwd=str(self.main),
                                  message=dict(content=content), **extra)), file=f)

    def call(self, name, tool="Read", target=None, key="a"):
        self.add(name, [dict(type="tool_use", id=key, name=tool,
                       input=dict(file_path=target or self.file, content="PRIVATE_ARGUMENT"))], "assistant")

    def result(self, name, error=False, key="a", **data):
        self.add(name, [dict(type="tool_result", tool_use_id=key, is_error=error,
                            content="PRIVATE_OUTPUT")], toolUseResult=data)

    def search(self, level="", **extra):
        return web.api(self.db, "/api/search", dict(repo=str(self.other), involvement=level, **extra))

    def test_scanner_scope_and_evidence(self):
        self.add("request", "Please push ISL-Frontend after review")
        self.add("similar", "ISL-FrontendExtra")
        self.call("cross")
        self.result("cross", file=dict(filePath=self.file, numLines=480))
        main = str(self.main / "a.ts")
        self.call("cross", "Edit", main, "b")
        self.result("cross", key="b", filePath=main, structuredPatch=[{}])
        self.call("failed", "Edit")
        self.result("failed", True, filePath=self.file, structuredPatch=[{}])
        self.call("wrong")
        self.result("wrong", file=dict(filePath=main, numLines=1))
        self.scanner.scan()
        self.assertEqual(self.scanner.scan(), 0)
        self.assertEqual(self.search()["counts"], dict(any=4, mentioned=1, inspected=1,
                         changed=0, checkout=0, unverified=2, primary=0))
        for mode in ("phrase", "literal", "workflow"):
            self.assertEqual(self.search("mentioned", mode=mode, q="ISL-Frontend")["rows"][0]["native"], "request")
        row = self.search("inspected")["rows"][0]
        self.assertEqual(row["repo"], str(self.main))
        trace = web.api(self.db, "/api/trace", {"ref":row["ref"]})
        self.assertEqual(row["anchor"], trace["activity"][1]["ref"])
        self.assertEqual([x["level"] for x in trace["activity"]], [4, 3])
        self.assertTrue(all(x["result"] for x in trace["activity"]))
        self.assertNotIn("PRIVATE_", json.dumps(trace))
        self.assertNotIn("PRIVATE_", "".join(self.db.iterdump()))
        self.assertFalse(self.search("primary")["rows"])
        self.assertFalse(self.db.execute("SELECT 1 FROM repo_signal WHERE repo=? AND level=1",
                                         (str(self.main),)).fetchone())

    def test_append_duplicate_and_replacement(self):
        self.call("pending", "Write")
        self.scanner.scan()
        self.assertEqual(self.search()["counts"]["unverified"], 1)
        self.result("pending", type="create", filePath=self.file)
        self.scanner.scan()
        self.assertEqual(self.search()["counts"]["changed"], 1)
        self.call("pending", "Write")
        self.scanner.scan()
        self.assertEqual(self.search()["counts"]["unverified"], 1)
        (self.folder / "pending.jsonl").write_text("{}\n")
        self.scanner.scan()
        self.assertEqual(self.search()["counts"]["any"], 0)
        with self.db:
            store.purge(self.db)
        for name in ("repo_signal", "repo_session", "repo_scan"):
            self.assertFalse(self.db.execute("SELECT 1 FROM " + name).fetchone())

    def test_codex_direct_commands(self):
        for name, cmd, code, stdout in [
                ("ok", "git status --short", 0, ""),
                ("fail", "git status", 1, ""),
                ("multi", "git status; echo done", 0, ""),
                ("commit", "git commit -m 'fix'", 0, "[main abcdef0] fix"),
                ("echo", "echo git status", 0, "git status")]:
            with (self.codex / (name+".jsonl")).open("w") as f:
                for kind, data in [
                    ("session_meta", dict(id=name, cwd=str(self.main))),
                    ("response_item", dict(type="function_call", call_id="abc", name="exec_command",
                       arguments=json.dumps(dict(cmd=cmd, workdir=str(self.other))))),
                    ("response_item", dict(type="function_call_output", call_id="abc",
                       output=json.dumps(dict(exit_code=code, output=stdout))))]:
                    print(json.dumps(dict(type=kind, payload=data)), file=f)
        self.scanner.scan()
        self.assertEqual(self.search()["counts"]["unverified"], 3)
        self.assertEqual(self.search("changed")["rows"][0]["native"], "commit")
        self.assertEqual(self.search("inspected")["rows"][0]["native"], "ok")

    def test_direct_wrapper_and_unverified_wrapper(self):
        for name, prefix in (("direct", ""), ("compound", "let x=1; ")):
            args = json.dumps(dict(cmd="git status", workdir=str(self.other)))
            with (self.codex / (name + ".jsonl")).open("w") as f:
                for kind, data in [
                    ("session_meta", dict(id=name, cwd=str(self.main))),
                    ("response_item", dict(type="custom_tool_call", name="exec", call_id="abc",
                         input=prefix+"text(await tools.exec_command("+args+"))")),
                    ("response_item", dict(type="custom_tool_call_output", call_id="abc",
                         output=[dict(text=json.dumps(dict(exit_code=0,output="PRIVATE_OUTPUT")))]))]:
                    print(json.dumps(dict(type=kind, payload=data)), file=f)
        self.scanner.scan()
        self.assertEqual([x["native"] for x in self.search("inspected")["rows"]], ["direct"])

    def test_pagination_and_new_alias(self):
        for number in range(web.PAGE + 1):
            self.add(str(number), "Review ISL-Frontend")
        self.scanner.scan()
        self.call("new")
        self.result("new", file=dict(filePath=self.file, numLines=1))
        self.scanner.scan()
        first = self.search("mentioned")
        self.assertTrue(first["more"])
        self.assertEqual(len(self.search("mentioned", offset=str(web.PAGE))["rows"]), 1)
        self.assertEqual(self.search("inspected")["rows"][0]["native"], "new")
        self.assertEqual(first["counts"]["any"], web.PAGE + 2)

    def test_backfill_without_changing_refs(self):
        self.call("old")
        self.result("old", file=dict(filePath=self.file, numLines=121))
        files, _ = discovery.inventory([("claude", self.folder)], self.root/"test.db")
        store.sync(self.db, "test", files, {})
        refs = [r[0] for r in self.db.execute("SELECT ref FROM event")]
        for _ in range(2):
            store.sync(self.db, "test", files, {}, git_roots=[self.root])
            self.assertEqual(self.search()["counts"]["inspected"], 1)
            self.assertEqual(refs, [r[0] for r in self.db.execute("SELECT ref FROM event")])
            self.assertEqual(self.db.execute("SELECT count(*) FROM repo_signal").fetchone()[0], 1)
