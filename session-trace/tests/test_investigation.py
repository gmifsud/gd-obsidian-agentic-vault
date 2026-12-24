import http.client
import json
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

from session_trace import discovery, identity, links, query, store, web

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class Investigation(unittest.TestCase):
    def setUp(self):
        discovery.LOCAL.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=discovery.LOCAL)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "sample.sqlite3"
        self.data = self.root / "fixtures"
        shutil.copytree(FIXTURES, self.data)
        self.main = self.data / "claude/demo.jsonl"
        with self.main.open("a", encoding="utf-8") as f:
            print(json.dumps({"sessionId": "cc-demo", "type": "user",
                              "toolUseResult": {"agentId": "worker", "output": "SECRET_PAYLOAD"},
                              "message": {"content": [{"type": "tool_result", "tool_use_id": "delegate"}]}}), file=f)
            print(json.dumps({"sessionId": "cc-demo", "type": "user",
                              "message": {"content": "<img src=x onerror=alert(1)> SampleMarkup"}}), file=f)
        self.db = store.connect(self.path, True)
        self.addCleanup(self.db.close)
        self.sync()

    def sync(self, namespace="test"):
        files, _ = discovery.inventory([(p, self.data / p) for p in store.ADAPTERS], self.path)
        return store.sync(self.db, namespace, files, {})

    def test_worker_scope_and_ambiguity(self):
        worker = query.search(self.db, "worker")[0]
        self.sync("different-host")
        link, = links.connections(self.db, worker["session"])
        self.assertEqual(link["basis"], "observed")
        self.assertTrue(link["layout_agrees"])
        self.assertEqual(query.trace(self.db, link["evidence"]["refs"][0], 0, 0)[0]["kind"], "result")
        shutil.copyfile(self.main, self.main.with_name("copy.jsonl"))
        self.sync()
        candidates = links.connections(self.db, worker["session"])
        self.assertEqual([x["basis"] for x in candidates], ["ambiguous"] * 2)
        self.assertEqual(sum(x["layout_agrees"] for x in candidates), 1)
        self.assertNotIn(b"SECRET_PAYLOAD", self.path.read_bytes())

    def test_codex_parent_and_fork(self):
        child = self.data / "codex/child.jsonl"
        child.write_text('{"type":"session_meta","payload":{"id":"cx-child","parent_thread_id":"cx-demo",'
                         '"forked_from_id":"missing","forked_from_ordinal_exclusive":12}}\n'
                         '{"type":"response_item","payload":{"type":"function_call","name":"example"}}\n')
        self.sync()
        row, = query.search(self.db, "example")
        parent, fork = links.connections(self.db, row["session"])
        self.assertEqual(parent["peer"]["native"], "cx-demo")
        self.assertEqual(fork["basis"], "unavailable")
        self.assertEqual(fork["evidence"]["boundary"], 12)
        self.assertEqual(parent["evidence"]["byte"], 0)

    def test_upgrade_v1(self):
        v1 = self.root / "previous.db"
        with closing(sqlite3.connect(v1)) as old:
            old.executescript(store.SCHEMA)
            old.execute(f"PRAGMA application_id={store.APP_ID}")
            old.execute("PRAGMA user_version=1")
            old.execute("ATTACH ? AS sample", (str(self.path),))
            for table in ("source", "session", "event", "relationship", "diagnostic"):
                old.execute(f"INSERT INTO {table} SELECT * FROM sample.{table}")
            old.execute("INSERT INTO words(rowid,text) SELECT id,text FROM event WHERE text!=''")
            old.commit()
        with closing(store.connect(v1, True)) as db:
            files, _ = discovery.inventory([(p, self.data / p) for p in store.ADAPTERS], v1)
            self.assertEqual(store.sync(db, "test", files, {})["added"], 0)
            for table in ("header", "delegation"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 1)
            self.assertEqual(query.search(db, "worker"), query.search(self.db, "worker"))
            plan = db.execute("EXPLAIN QUERY PLAN SELECT origin FROM relationship WHERE target=? AND type='result'", ("ref",))
            self.assertIn("incoming", plan.fetchone()[3])
            self.assertFalse(db.execute("SELECT * FROM pending_links").fetchall())

    def test_git_identity(self):
        repo, tree = self.root / "main", self.root / "branch"
        git = repo / ".git"
        (git / "objects").mkdir(parents=True)
        (git / "HEAD").write_text("ref: refs/heads/main")
        admin = git / "worktrees" / "branch"
        admin.mkdir(parents=True)
        tree.mkdir()
        (tree / ".git").write_text("gitdir: " + str(admin))
        (admin / "gitdir").write_text(str(tree / ".git"))
        (admin / "commondir").write_text("../..")
        for cwd in (tree, repo):
            self.assertEqual(identity.git_checkout(str(cwd), [self.root]), (str(repo), str(cwd)))
        self.assertEqual(identity.git_checkout(str(tree), [tree]), (None, None))
        self.assertEqual(identity.git_checkout("/mnt/d/not-a-mapping", [self.root]), (None, None))

    def test_pages_and_filters(self):
        result = web.api(self.db, "/api/search", {"q": "DefaultAzureCredential", "provider": "claude",
                                                  "day": "2026-01-02", "kind": "message"})
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(len(web.api(self.db, "/api/search", {})["rows"]), 3)
        self.assertEqual(len(web.api(self.db, "/api/search", {"mode": "literal", "q": "--verbose"})["rows"]), 2)
        self.assertFalse(web.api(self.db, "/api/search", {"offset": "5"})["rows"])

    def test_http_boundary(self):
        with web.server(self.path, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                address = f"127.0.0.1:{server.server_port}"
                def guide(origin="http://" + address):
                    with closing(http.client.HTTPConnection(address, timeout=3)) as c:
                        c.request("POST", "/api/guide", "{}", {"Origin": origin,
                                  "Content-Type": "application/json"})
                        response = c.getresponse()
                        return response.status, response.read()

                original = server.database
                server.database = self.root / "index.sqlite3"
                with closing(sqlite3.connect(server.database)) as target:
                    self.db.backup(target)
                self.assertEqual(guide(), (200, b"null"))
                (self.root / web.GUIDE).write_text("# Private guide", encoding="utf-8")
                self.assertEqual(guide(), (200, b'"# Private guide"'))
                self.assertEqual(guide("https://example.invalid")[0], 403)
                server.database = original
                self.assertEqual(guide(), (200, b"null"))
                for host, origin, code in [(address, "http://" + address, 200),
                                            (address, "https://example.invalid", 403),
                                            ("untrusted", "http://untrusted", 403)]:
                    with closing(http.client.HTTPConnection(address, timeout=3)) as c:
                        c.request("POST", "/api/search", "{}", {"Host": host, "Origin": origin,
                                                                 "Content-Type": "application/json"})
                        response = c.getresponse()
                        self.assertEqual(response.status, code)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertNotIn(b"SECRET_PAYLOAD", response.read())
                with closing(http.client.HTTPConnection(address, timeout=3)) as c:
                    c.request("GET", "/.local/index.sqlite3")
                    self.assertEqual(c.getresponse().status, 404)
            finally:
                server.shutdown()
                thread.join()
