import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_formats
from scripts import topics_service as service


class TaxonomyTests(unittest.TestCase):
    setUp = test_formats.FormatTests.setUp
    profile = test_formats.FormatTests.profile

    def enable(self):
        s = self.s
        s.jsave(s._ytlib_file(), {"hist": [{"id":"a"*11,"title":"Sport"}]})
        d = s._sh_load()
        p = s._personal_init(d)
        p.update(long={"old": 5}, short={"bad": None}, removed_short=["x"], removed_long=["y"])
        s.jsave(s._shorts_file(), d)
        lane = dict(ids={}, seedIds={}, history={}, channels={}, clues={})
        self.catalog = dict(version=1, owner="example", labels={"c":"Sport", "1":"Scacchi"},
                            parents={"1":"c"}, short=dict(lane), long=dict(lane, history={"1":5},
                            ids={"a"*11:"1"}, channels={self.cid:"1"}, clues={"chess":"1"}))
        self.path = Path(s._shorts_file()).with_name("topics.catalog.json")
        self.path.write_text(json.dumps(self.catalog))

    def test_manual_migration_and_actions(self):
        self.enable()
        s = self.s
        d = s._sh_load()
        for kind in ("short","long"):
            self.assertFalse(d[s.PERSONAL_SCOPE][kind])
            self.assertNotIn("removed_"+kind, d[s.PERSONAL_SCOPE])
            self.assertEqual(d[s.FORMAT_KEY][kind]["kw"], {})
        self.assertIn("Scacchi",self.profile("long")["query_kw"])
        self.assertNotIn("Scacchi",self.profile("short")["query_kw"])
        self.assertEqual(s.rec_set({"personal":dict(kind="long",word="Sport",action="pause")})[0],200)
        self.assertFalse(self.profile("long")["query_kw"])
        self.assertEqual(s.rec_set({"personal":dict(kind="long",word="old",action="more")})[0],400)
        self.assertEqual(s.rec_set({"personal":dict(kind="long",word="Sport",action="resume")})[0],200)
        self.assertTrue(self.profile("long")["query_kw"])
        s._req.user = "different"
        self.assertNotIn(s.TAX_KEY,s._sh_load())

    def test_known_unseen_and_reset(self):
        self.enable()
        s = self.s
        profile = self.profile("long")
        match = lambda v:s._tax_match(profile, dict(id="z"*11, title=v))
        self.assertGreater(match("chess news")[0],0)
        self.assertEqual(match("vacanze"), (0,[]))
        item = dict(id="a"*11, authorId=self.cid, title="Partita", src="trend")
        lib = dict(subs={},skip=set(),started=set(),blocked={})
        self.assertEqual(s.home_rank(profile,lib,[[item]],1)[0]["recReason"]["term"],"Scacchi")
        s.rec_reset()
        self.assertFalse(self.profile("long")["query_kw"])

    def test_signal_queue_separate_refresh_no_replays(self):
        self.enable()
        s = self.s
        for kind in ("short","long"):
            for _ in range(3):
                self.assertEqual(s.rec_signal(dict(id="b"*11, title="Test", author="Creator",
                    kind=kind, watched=30, len=30))[1]["applied"],1)
            d = s._sh_load()
            self.assertEqual(len(d[s.TAX_KEY][kind]["events"]),1)
            self.assertIs(d[s.TAX_KEY][kind]["pending"]["b"*11], True)
            self.assertEqual(d[s.FORMAT_KEY][kind]["kw"], {})
        self.catalog["short"]["ids"] = {"b"*11:"1"}
        self.path.write_text(json.dumps(self.catalog))
        s._tax_read.cache_clear()
        choices=s.rec_get()[1]["personal"]["choices"]
        self.assertEqual(choices["short"][1]["support"],1)
        self.assertEqual(choices["long"][1]["support"],5)

    def test_history_required_before_migration_and_after_clear(self):
        self.enable()
        s = self.s
        for history in ([], [{"id":"a"*11,"music":True}]):
            s.jsave(s._ytlib_file(), {"hist":history})
            self.assertNotIn(s.TAX_KEY, s._sh_load())
        s.jsave(s._ytlib_file(), {"hist":[{"id":"a"*11}]})
        self.assertTrue(s.rec_get()[1]["personal"]["taxonomy"])
        s.jsave(s._ytlib_file(), {"hist":[]})
        self.assertNotIn("taxonomy", s.rec_get()[1]["personal"])
        self.assertNotIn("_taxonomy", self.profile("short"))

    def test_budget_and_minimisation(self):
        self.enable()
        with tempfile.TemporaryDirectory() as folder, patch.object(service.api,"request") as post:
            ledger=Path(folder)/"costs.json"
            with self.assertRaises(RuntimeError):
                service.classify([["Title","Channel"]], self.catalog, ledger, limit=1)
            snapshot=dict(home=True,learn=False,owner="example",authorized=True,
                          history={"long":{"b"*11:["Title","Creator","cid"]}},long=["b"*11])
            self.assertEqual(service.update(self.catalog,snapshot,ledger),0)
            post.assert_not_called()
            snapshot["learn"]=True
            post.return_value=dict(choices=[dict(finish_reason="stop",message=dict(content='{"risultati":[[1,1]]}'))],
                                   usage=dict(prompt_tokens=20,completion_tokens=10))
            self.assertEqual(service.update(self.catalog,snapshot,ledger),1)
            self.assertNotIn(b"bbbbbbbbbbb",post.call_args.args[0])
            self.assertEqual(service.update(self.catalog,snapshot,ledger),0)
            post.assert_called_once()
