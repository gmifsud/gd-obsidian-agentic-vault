import json
import os
import unittest
from unittest.mock import patch

import test_activity
import test_git_evidence
from session_trace import actions, local_proof, web


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.fx = test_activity.RepositoryDiscovery()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        git = test_git_evidence.GitEvidenceCase("test_patch_equivalence_and_ancestry")
        git.setUp()
        self.addCleanup(git.doCleanups)
        self.fixture = git
        self.repo, self.oid = git.repo, git.base
        self.fx.scanner.git_roots.append(self.repo)
        self.db = self.fx.db

    def command(self, name, command, output, exit_code=0, fork=False):
        meta = dict(id=name, cwd=str(self.fx.main))
        if fork:
            meta["forked_from_id"] = "previous"
        with (self.fx.codex / (name+".jsonl")).open("w") as f:
            for kind, data in [
                ("session_meta",meta),
                ("response_item",dict(type="function_call",name="exec_command",call_id="a",
                     arguments=json.dumps(dict(cmd=command,workdir=str(self.repo))))),
                ("response_item",dict(type="function_call_output",call_id="a",
                     output=json.dumps(dict(exit_code=exit_code,output=output))))]:
                print(json.dumps(dict(type=kind,payload=data,timestamp="2026-12-17T01:00:00Z")),file=f)

    def search(self, action):
        return web.api(self.db,"/api/search",dict(repo=str(self.repo),action=action))["rows"]

    def test_confirmed_and_negative_controls(self):
        oid = self.oid[:10]
        ack = f"abcdef1234..{oid} main -> main"
        self.command("commit","git commit -m 'ok'",f"[main {oid}] ok")
        self.command("push","git push origin main",ack)
        self.command("partial","git push origin main",ack+"\n ! [rejected] other -> other",1)
        self.command("nochange","git push origin main","Everything up-to-date")
        self.command("dry","git push --dry-run origin main",ack)
        self.command("compound","git push origin main; echo ok",ack)
        self.command("fork","git push origin main",ack,fork=True)
        self.command("unknown","git commit -m 'bad'","[main abcdef0123] fake")
        self.command("injection","echo 'git push origin main'","PRIVATE_OUTPUT\n"+ack)
        self.fx.scanner.scan()
        hits = self.search("push")
        self.assertEqual([x["native"] for x in hits],["push"])
        self.assertEqual(hits[0]["actions"]["push"]["actor"],"performed")
        self.assertEqual(hits[0]["actions"]["push"]["revision"],self.oid)
        self.assertEqual({x["native"] for x in self.search("commit")},{"commit","push"})
        self.assertEqual(len(self.search("review")),7)
        self.assertNotIn("PRIVATE_OUTPUT","".join(self.db.iterdump()))
        with patch.dict(os.environ,SESSION_TRACE_ACTIONS="0"):
            self.assertNotIn("actions",self.search("")[0])
        self.assertEqual(self.fx.scanner.scan(),0)

    def replay_log(self):
        log = self.repo/".git/logs/refs/remotes/origin/main"
        log.parent.mkdir(parents=True,exist_ok=True)
        log.write_text("0"*40+" "+self.oid+" A <a@example.invalid> 1700000000 +0000\tupdate by push\n")
        self.command("later",f"cd '{self.repo}' && git status; tail -4 previous.log",
                     f"abcdef1234..{self.oid[:10]} main -> main")
        self.fx.scanner.scan()
        return log

    def test_reading_a_log_is_not_execution(self):
        self.replay_log()
        row = self.search("push")[0]
        fact = row["actions"]["push"]
        self.assertEqual(fact["actor"],"observed")
        self.assertTrue(fact["reported"].startswith("2023"))
        self.assertTrue(fact["checked"])
        self.assertEqual(row["anchor"],fact["ref"])
        trace = web.api(self.db,"/api/trace",dict(ref=fact["ref"]))
        self.assertTrue(any(x["ref"]==fact["result"] for x in trace["rows"]))
        self.assertIsNone(local_proof.pushed(self.repo,"../main",self.oid,fact["timestamp"]))
        self.assertIsNone(local_proof.pushed(self.repo,"main",self.oid,"2020-01-01T00:00:00Z"))

    def test_changed_and_inspected_overlap(self):
        self.fx.call("both")
        self.fx.result("both",file=dict(filePath=self.fx.file,numLines=1))
        self.fx.call("both","Edit",key="b")
        self.fx.result("both",key="b",filePath=self.fx.file,structuredPatch=[{}])
        self.fx.scanner.scan()
        for action in ("inspect","change"):
            row = self.fx.search(action=action)["rows"][0]
            self.assertEqual(row["actions"][action]["actor"],"performed")
        self.assertFalse(self.fx.search(action="push")["rows"])
        self.fx.call("both","Edit",key="b")
        self.fx.scanner.scan()
        self.assertFalse(self.fx.search(action="change")["rows"])
        self.assertTrue(self.fx.search(action="review")["rows"])

    def test_output_must_identify_the_target(self):
        def proof(output):
            return list(actions.parse(None,"git -C /test worktree list",output,True,None,True,
                                      lambda _:("/test","/test")))
        self.assertFalse(proof("/other abcdef01 [main]"))
        self.assertFalse(proof("Warning: truncated output\n/test abcdef01 [main]"))
        self.assertTrue(proof("/test abcdef01 [main]"))

    def test_temporary_git_failure_is_retried(self):
        with patch.object(local_proof,"_lookup",side_effect=[OSError(),(self.oid,"time")]) as lookup:
            self.assertEqual(local_proof.commit(self.repo,self.oid),(self.oid,"time"))
            self.assertEqual(lookup.call_count,2)
        with patch.object(local_proof,"_lookup",side_effect=OSError()):
            with self.assertRaises(OSError):
                local_proof.commit(self.repo,self.oid)

    def test_batch_requires_ordered_complete_mapping(self):
        js = ("const cmds=[\x60git -C "+self.repo.as_posix()+" ls-remote origin refs/heads/main\x60,"
              "\x60git -C "+self.fx.main.as_posix()+" status\x60];await Promise.allSettled("
              "cmds.map(cmd=>tools.exec_command({cmd}))).then(a=>a.forEach(x=>text(x.value??x)));")
        blocks = [dict(text=json.dumps(dict(exit_code=0,output=s))) for s in
                  [self.oid+"\trefs/heads/main\n",""]]
        for name,script,outputs in [("mapped",js,blocks),("short",js,blocks[:1]),
                                    ("reordered",js.replace("a.forEach","a.reverse().forEach"),blocks),
                                    ("truncated",js,[dict(text="Warning: truncated output"),*blocks])]:
            with (self.fx.codex/(name+".jsonl")).open("w") as f:
                for kind,data in [
                    ("session_meta",dict(id=name,cwd=str(self.fx.main))),
                    ("response_item",dict(type="custom_tool_call",name="exec",call_id="batch",input=script)),
                    ("response_item",dict(type="custom_tool_call_output",call_id="batch",output=outputs))]:
                    print(json.dumps(dict(type=kind,payload=data)),file=f)
        self.fx.scanner.scan()
        self.assertEqual([x["native"] for x in self.search("inspect")],["mapped"])
        self.assertEqual(self.search("commit")[0]["actions"]["commit"]["actor"],"observed")
        with self.db:
            self.db.execute("UPDATE source SET state='missing'")
        self.assertFalse(self.search("inspect"))
        self.assertFalse(self.search("commit"))

    def test_legacy_and_action_filters_compose(self):
        self.command("observed","git status --short","")
        self.fx.scanner.scan()
        for mode in ("phrase","literal"):
            result = web.api(self.db,"/api/search",dict(repo=str(self.repo),action="inspect",
                               mode=mode,q="exec_command",involvement="inspected"))
            self.assertEqual(len(result["rows"]),1)
            self.assertFalse(self.search("change"))
        with self.assertRaises(ValueError):
            self.search("unrecognised")
