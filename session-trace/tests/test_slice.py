import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from session_trace import discovery, query, store, normalize

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MAP = {normalize.path("C:/demo/platform"): "platform", normalize.path("C:/demo/platform-wt"): "platform"}


class Slice(unittest.TestCase):
    def setUp(self):
        discovery.LOCAL.mkdir(mode=0o700, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=discovery.LOCAL)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "test.sqlite3"
        self.data = self.root / "fixtures"
        shutil.copytree(FIXTURES, self.data)
        self.cx = self.data / "codex/demo.jsonl"
        self.db = store.connect(self.path, True)
        self.addCleanup(self.db.close)

    def sync(self, rebuild=False):
        files, _ = discovery.inventory([(p, self.data / p) for p in store.ADAPTERS], self.path)
        return store.sync(self.db, "test", files, MAP, rebuild)

    def append(self, raw):
        with self.cx.open("ab") as stream:
            stream.write(raw)

    def test_idempotence_and_rebuild(self):
        originals = {p: p.read_bytes() for p in self.data.rglob("*.jsonl")}
        self.assertEqual(self.sync()["added"], 13)
        hits = query.search(self.db, "DefaultAzureCredential", repo="platform", group="session")
        self.assertEqual([x["provider"] for x in hits], ["claude", "codex"])
        self.assertEqual(len({x["events"][0]["worktree"] for x in hits}), 2)
        self.assertEqual(self.sync()["added"], 0)
        self.assertEqual(self.sync(True)["events"], 13)
        self.assertEqual(hits, query.search(self.db, "DefaultAzureCredential", repo="platform", group="session"))
        self.assertTrue(all(p.read_bytes() == raw for p, raw in originals.items()))
        with self.db:
            store.purge(self.db)
        self.assertFalse(query.search(self.db, "Investigate"))
        self.assertFalse(self.db.execute("PRAGMA foreign_key_check").fetchall())

    def test_trace(self):
        self.sync()
        ref = query.search(self.db, "shell", kind="call")[0]["ref"]
        timeline = query.trace(self.db, ref)
        self.assertEqual([r["kind"] for r in timeline], ["message", "message", "call", "result", "message", "summary"])
        self.assertEqual(timeline[0]["timestamp"], timeline[1]["timestamp"])
        self.assertIsNone(timeline[2]["timestamp"])
        self.assertEqual(timeline[3]["paired_ref"], ref)
        self.assertIsNone(timeline[3]["outcome"])
        self.assertEqual(query.trace(self.db, ref, 1, 1), timeline[1:4])
        self.assertEqual(query.trace(self.db, ref, 0, 0), timeline[2:3])
        self.assertIn("[REDACTED]", timeline[4]["text"])
        claude = query.trace(self.db, query.search(self.db, "Bash")[0]["ref"])
        self.assertEqual(claude[3]["paired_ref"], claude[2]["ref"])
        self.assertEqual(claude[3]["outcome"], "error")
        self.assertNotEqual(claude[2]["ref"], ref)
        worker = query.search(self.db, "worker")[0]
        self.assertEqual(worker["worker"], "worker")
        self.assertEqual(len(query.trace(self.db, worker["ref"])), 2)
        self.append(b'{"type":"response_item","payload":{"type":"function_call_output","call_id":"test-call"}}\n')
        self.sync()
        self.assertIsNone(query.trace(self.db, ref)[2]["paired_ref"])

    def test_search_modes(self):
        self.sync()
        search = lambda q, **kw: query.search(self.db, q, **kw)
        self.assertFalse(search("SummaryOnly"))
        self.assertEqual(len(search("src/auth.py", literal=True)), 2)
        self.assertEqual(len(search("py", literal=True)), 2)
        self.assertFalse(search("SRC/auth", literal=True))
        self.assertEqual(len(search("Investigate", role="user", branch="main")), 1)
        self.assertFalse(search("shell", since=normalize.utc("2025-01-01T00:00:00Z")))
        self.assertFalse(search("shell OR Bash"))
        self.assertEqual(len(search("shell OR Bash", fts=True)), 2)
        self.assertIn("[[Investigate]]", search("investigate")[0]["snippet"])
        with patch.object(query, "has_grams", return_value=False):
            self.assertEqual(len(search("--verbose", literal=True)), 2)
        self.assertEqual(normalize.checkout("/mnt/c/demo/platform", MAP), (None, None))

    def test_atomic_retry_and_partial(self):
        self.sync()
        before = self.db.execute("SELECT checkpoint FROM source WHERE provider='codex'").fetchone()[0]
        raw = '{"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"café"}]}}\n'.encode()
        split = raw.index("é".encode()) + 1
        self.append(raw[:split])
        self.sync()
        self.assertIn("partial", [r.get("state") for r in store.coverage(self.db)])
        self.assertEqual(self.db.execute("SELECT checkpoint FROM source WHERE provider='codex'").fetchone()[0], before)
        self.append(raw[split:])
        with patch.object(store, "correlate", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.sync()
        self.assertFalse(query.search(self.db, "café"))
        self.assertEqual(self.sync()["added"], 1)
        self.assertEqual(len(query.search(self.db, "café")), 1)
        self.assertEqual(self.sync()["added"], 0)

    def test_privacy_and_drift(self):
        self.append(b'invalid SECRET_BODY\n{"type":"response_item","payload":{"type":"odd"}}\n')
        self.append(b'{"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"a\\u001b[31m password=FAKE_PASS"}]}}\n')
        (self.data / "codex/ignored.txt").write_text("SECRET_BODY")
        self.sync()
        self.assertEqual(discovery.inventory([("codex", self.cx.parent)], self.path)[1], 1)
        warnings = store.coverage(self.db)
        self.assertTrue(any(w.get("reason") == "malformed" for w in warnings))
        self.assertTrue(any(w.get("label") == "odd" for w in warnings))
        for secret in (b"HIDDEN_", b"FAKE_SECRET", b"FAKE_PASS", b"SECRET_BODY"):
            self.assertNotIn(secret, self.path.read_bytes())
        self.assertNotIn("\x1b", query.search(self.db, "31m")[0]["snippet"])

    def test_changed_and_missing(self):
        self.sync()
        self.cx.write_bytes(b"{}\n")
        self.sync()
        self.assertFalse(query.search(self.db, "shell"))
        self.assertTrue(any(w.get("state") == "changed" for w in store.coverage(self.db)))
        (self.data / "claude/demo.jsonl").unlink()
        self.sync()
        self.assertEqual(query.search(self.db, "Bash")[0]["state"], "missing")

    def test_archive_and_copy(self):
        self.sync()
        original = query.search(self.db, "shell")[0]
        archive = self.cx.parent / "archive" / self.cx.name
        archive.parent.mkdir()
        self.cx.rename(archive)
        self.assertEqual(self.sync()["added"], 0)
        moved = query.search(self.db, "shell")[0]
        self.assertEqual(moved["ref"], original["ref"])
        self.assertEqual(moved["path"], str(archive))
        shutil.copyfile(archive, self.cx)
        self.sync()
        self.assertEqual(len({h["ref"] for h in query.search(self.db, "shell")}), 2)

    def test_fork_and_mixed_headers(self):
        self.sync()
        self.append(b'{"type":"session_meta","payload":{"id":"child","forked_from_id":"cx-demo","forked_from_ordinal_exclusive":1}}\n')
        self.append(self.cx.read_bytes().splitlines(keepends=True)[1])
        self.sync()
        child = next(h for h in query.search(self.db, "Investigate") if h["native"] == "child")
        self.assertEqual(len(query.trace(self.db, child["ref"])), 1)
        self.assertTrue(any(w.get("reason") == "multiple_ids" for w in store.coverage(self.db)))
        self.assertEqual(tuple(self.db.execute("SELECT fork,boundary FROM session WHERE native='child'").fetchone()), ("cx-demo", 1))

    def test_checkout_index(self):
        with patch.dict(os.environ):
            os.environ.pop("SESSION_TRACE_DB", None)
            self.assertEqual(discovery.database_path(), FIXTURES.parent / ".local/index.sqlite3")
            os.environ["SESSION_TRACE_DB"] = str(FIXTURES.parent / "unprotected.db")
            with self.assertRaises(ValueError):
                discovery.database_path()

    def test_index_guard(self):
        for parent in ("Dropbox", "OneDrive - sample", "repo"):
            directory = self.root / parent
            if parent == "repo":
                (directory / ".git").mkdir(parents=True)
            with patch.dict(os.environ, SESSION_TRACE_DB=str(directory / "a.db")), self.assertRaises(ValueError):
                discovery.database_path()
        unrelated = self.root / "unrelated.db"
        with sqlite3.connect(unrelated) as connection:
            connection.execute("CREATE TABLE unrelated(a)")
        connection.close()
        with self.assertRaises(ValueError):
            store.connect(unrelated, True)

    def test_json_cli(self):
        def run(*args, expected=0):
            proc = subprocess.run([sys.executable, "-m", "session_trace", *args, "--json"],
                                  env=dict(os.environ, SESSION_TRACE_DB=str(self.path)),
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, expected, proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(run("sync", "--namespace", "test", "--codex", str(self.cx.parent))["results"]["events"], 6)
        hit = run("search", "Investigate", "--until", "2026-01-02")["results"][0]
        self.assertEqual(run("trace", hit["ref"])["results"][0]["ref"], hit["ref"])
        self.assertEqual(run("search", "missing")["message"], query.EMPTY)
        run("search", "--fts", '"', expected=2)
        run("search", "--since", "invalid", "x", expected=2)
        run("purge", expected=2)
        run("rebuild", "--namespace", "test", "--codex", str(self.cx.parent), "--confirm")
        self.assertEqual(run("purge", "--confirm")["results"]["events"], 0)
        self.assertFalse(run("search", "Investigate")["results"])
