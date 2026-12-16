"""Run with unittest on the isolated Raspberry staging copy."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from server import tubehaus_server as ts


class BlindReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = patch.multiple(ts, STATE=tmp.name, ACCOUNTS=True, setup={"needed": False},
                             settings_owner=lambda: "alice")
        cfg.start()
        self.addCleanup(cfg.stop)
        self.folder = Path(tmp.name) / "blind-review"
        self.folder.mkdir()
        rows = [dict(id=str(n), title="Title", channel="Name", description="", seconds=200,
                     predictions={"A":"Sport","B":None}) for n in range(500)]
        (self.folder / "blind-v1.json").write_text(json.dumps(dict(
            rows=rows, categories=["Sport","Viaggi"], accepted=1800, population=2000)))

    def test_owner_and_stale(self):
        for user in [None,"bob"]:
            for body in [None,{}]:
                self.assertEqual(ts.blind_review(user,body)[0],403)
        self.assertTrue(ts.personal("/api/p/server/validation"))
        view = ts.blind_review("alice")[1]
        answer = dict(id="0",revision=view["revision"],main="Sport")
        for extra, code in [({"revision":"x"},409),({"secondary":"Sport"},400),({"main":"fake"},400)]:
            self.assertEqual(ts.blind_review("alice",dict(answer,**extra))[0],code)
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _: ts.blind_review("alice",answer)[0],range(2)))
        self.assertEqual(sorted(codes),[200,409])
        self.assertEqual(ts.blind_review("alice")[1]["done"],1)

    def test_completion(self):
        pair = ts._blind_scores([{"predictions":{"A":"Sport","B":"Viaggi"}},
                                 {"predictions":{"A":"Viaggi","B":None}}],
                                [("Sport",None),("Viaggi",None)])
        self.assertEqual([x["shared"] for x in pair],[[1,1],[0,1]])
        view = ts.blind_review("alice")[1]
        for n in range(500):
            self.assertEqual(set(view),{"done","total","categories","video","revision"})
            self.assertEqual(set(view["video"]),{"id","title","channel","description","seconds"})
            choice = dict(insufficient=True) if n==0 else dict(main="Viaggi",secondary="Sport")
            code,view = ts.blind_review("alice",dict(choice,id=str(n),revision=view["revision"]))
            self.assertEqual(code,200)
        self.assertEqual(view["insufficient"],1)
        self.assertEqual(view["results"][0]["counts"],{"Viaggi":[0,499]})
        self.assertEqual(view["results"][1]["counts"],{})
        self.assertEqual(ts.blind_review("alice")[1],view)
        self.assertEqual(ts.blind_review("alice",{})[0],409)
