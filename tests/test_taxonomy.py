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

    def test_catalog_replacement_with_same_timestamp_and_size(self):
        self.enable()
        s = self.s
        # Reproduce inode reuse even on systems with finer timestamps.
        stamp = s._tax_stamp
        for label, inode in [("Sport", 1), ("Rugby", 2), ("Boxer", 1)]:
            self.catalog["labels"]["c"] = label
            s.jsave(str(self.path), self.catalog)
            s._os.utime(self.path, (1700000000, 1700000000))
            def identity(path):
                return (1700000000, 0, inode, self.path.stat().st_size) if Path(path) == self.path else stamp(path)
            with patch.object(s, "_tax_stamp", identity):
                catalog = s._tax_catalog()
                self.assertEqual(catalog["labels"]["c"], label)
                self.assertIs(s._tax_catalog(), catalog)

    def test_history_replacement_with_same_timestamp(self):
        self.enable()
        s = self.s
        path = s._ytlib_file()
        for rows, expected in [([{"id":"!" * 11}], False), ([{"id":"a" * 11}], True), ([], False)]:
            s.jsave(path, {"hist":rows})
            s._os.utime(path, (1700000000, 1700000000))
            self.assertEqual(bool(s._tax_catalog()), expected)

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

    def test_exclusion_and_response_queue(self):
        self.enable()
        s = self.s
        self.catalog.update(excluded=["1"], preview=True)
        self.catalog["labels"]["1"] = "Musica e concerti"
        self.path.write_text(json.dumps(self.catalog))
        profile = self.profile("long")
        self.assertFalse(profile["query_kw"])
        self.assertFalse(profile["kw"])
        self.assertEqual(profile["_taxonomy"]["rows"][0]["support"], 0)
        self.assertTrue(s._tax_exclude(profile["_taxonomy"],dict(id="a"*11)))
        self.assertTrue(s._tax_exclude(profile["_taxonomy"],dict(id="b"*11,title="Concerto completo")))
        self.assertEqual(s.rec_set({"personal":dict(kind="long",word="Musica e concerti",action="resume")})[0],400)
        body = dict(recommendedVideos=[dict(videoId="a"*11,title="Example"),
                                       dict(videoId="b"*11,title="Interview",author="Test")])
        filtered = s._tax_related(body)
        self.assertEqual(len(body["recommendedVideos"]),2)
        self.assertEqual(len(filtered["recommendedVideos"]),1)
        queue = json.loads(self.path.with_name("topics.queue.long.json").read_text())
        self.assertEqual(queue["b"*11][1:], ["Interview", "Test"])
        self.assertNotIn("a"*11,queue)
        s._req.user = "other"
        self.assertIs(s._tax_related(body),body)

    def test_preview_before_watch_separate_budget_and_no_learning(self):
        self.enable()
        self.catalog.update(preview=True)
        vid = "b"*11
        snap = dict(owner="example",home=True,learn=True,authorized=True,hasHistory=True,
                    history={"long":{}},candidates={"long":{vid:["Chess","Club"]}})
        with patch.object(service,"classify",return_value=[1]) as classify:
            self.assertEqual(service.update(self.catalog,snap,None),1)
            self.assertEqual(classify.call_args.kwargs["limit"],4_000_000)
            self.assertNotIn(vid,self.catalog["long"]["ids"])
            self.assertEqual(self.catalog["long"]["history"],{"1":5})
            self.assertEqual(service.update(self.catalog,snap,None),0)
            self.path.write_text(json.dumps(self.catalog))
            profile = self.profile("long")
            self.assertGreater(self.s._tax_match(profile, dict(id=vid))[0],0)
            snap.update(long=[vid],history={"long":{vid:["Chess","Club","cid"]}})
            self.assertEqual(service.update(self.catalog,snap,None),1)
            self.assertEqual(self.catalog["long"]["ids"][vid],"1")
            self.assertNotIn(vid,self.catalog["long"]["predicted"])
            from scripts.topics_train import confirmed_rows
            self.assertEqual(confirmed_rows(self.catalog["long"],snap["history"]["long"]),
                             [("Chess","Club","1")])
            self.assertEqual(confirmed_rows(self.catalog["long"],{}),[])
            classify.assert_called_once()

    def test_preview_requires_opt_in_and_history(self):
        self.enable()
        snap = dict(owner="example",home=True,learn=True,authorized=True,hasHistory=True,
                    history={},candidates={"short":{"b"*11:["Title","Channel"]}})
        with patch.object(service,"classify") as classify:
            self.assertEqual(service.update(self.catalog,snap,None),0)
            self.catalog["preview"] = True
            self.assertEqual(service.update(self.catalog,snap | dict(hasHistory=False),None),0)
            classify.assert_not_called()
            classify.side_effect = RuntimeError("Monthly classification budget reached")
            self.assertEqual(service.update(self.catalog,snap,None),0)
            self.assertEqual(self.catalog["short"]["predicted"],{})

    def test_local_rules_abstain_on_conflict_and_duplicates(self):
        s = self.s
        rows = [(f"Scacchi finale {i}", "Club", "1") for i in range(6)]
        self.assertFalse(s._topic_fit([rows[0]] * 10))
        rules = s._topic_fit(rows)
        self.assertEqual(s._topic_local(rules, "Scacchi finale", "Club"), "1")
        self.assertIsNone(s._topic_local(rules, "Argomento ignoto", "Club"))
        rules["w:finale"] = ["2", 7, 7]
        self.assertIsNone(s._topic_local(rules, "Scacchi finale", "Club"))

    def test_hybrid_ranking_and_history_limit(self):
        self.enable()
        s = self.s
        self.catalog["preview"] = True
        self.catalog["long"]["localRules"] = s._topic_fit(
            [(f"Scacchi finale {i}", "Club", "1") for i in range(8)])
        self.path.write_text(json.dumps(self.catalog))
        profile = self.profile("long")
        local = dict(id="x"*11, title="Scacchi finale", author="Club")
        unknown = dict(id="y"*11, title="Qualcosa", author="Club")
        self.assertGreater(s._tax_match(profile,local)[0],0)
        s._tax_candidates(profile, [(1,local),(0,unknown)])
        queue = json.loads(self.path.with_name("topics.queue.long.json").read_text())
        self.assertEqual(list(queue),[unknown["id"]])
        data = {x["id"]:[x["title"],x["author"]] for x in (local,unknown)}
        snap = dict(owner="example",home=True,learn=True,authorized=True,
                    history={"long":{}},hasHistory=True,candidates={"long":data})
        with patch.object(service,"classify",return_value=[1]) as classify:
            self.assertEqual(service.update(self.catalog,snap,None),1)
            self.assertEqual(classify.call_args.args[0],[["Qualcosa","Club"]])
            self.assertNotIn(local["id"], self.catalog["long"]["ids"])
        self.catalog["long"]["predicted"].clear()
        snap.update(long=list(data),history={"long":data},candidates={})
        with patch.object(service,"classify",side_effect=RuntimeError("budget")) as classify:
            self.assertEqual(service.update(self.catalog,snap,None),1)
            self.assertEqual(classify.call_args.args[0],[["Qualcosa","Club"]])
            self.assertEqual(self.catalog["long"]["ids"][local["id"]],"1")
            self.assertNotIn(unknown["id"],self.catalog["long"]["ids"])
            self.assertNotIn(local["id"],self.catalog["long"].get("confirmed", {}))
        self.catalog["excluded"] = ["1"]
        self.assertTrue(s._tax_exclude(s._tax_policy(self.catalog,"long"),local))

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
