import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import topics_discovery as d, topics_service as service


class Discovery(unittest.TestCase):
    def setUp(self):
        self.rows = {f"x{i:010d}": [f"Titolo {i}", f"Canale {i%3}", f"private{i%3}"] for i in range(10)}
        self.data = dict(owner="example", labels={"1":"Scacchi","c:Sport":"Sport"}, parents={"1":"c:Sport"})
        for kind in service.KINDS:
            self.data[kind] = dict(ids=dict.fromkeys(self.rows, ""), seedIds=dict.fromkeys(self.rows), history={})
        self.reply = dict(gruppi=[
            dict(categoria="Scienza", tema="Geologia", video=list(range(1,6))),
            dict(categoria="Scienza", tema="Fisica", video=list(range(6,11)))])
        self.ask = Mock(return_value=self.reply)

    def test_creation_and_separate_evidence(self):
        self.assertEqual(d.discover(self.data,"short",self.rows,self.ask),10)
        self.assertEqual(self.data["parents"]["2"],"c:Scienza")
        self.assertEqual(self.data["short"]["history"],{"2":5,"3":5})
        self.assertFalse(any(self.data["long"]["ids"].values()))
        self.assertEqual(self.ask.call_count,2)
        payload = json.dumps(self.ask.call_args.args[1])
        self.assertNotIn("private",payload)
        self.assertNotIn(next(iter(self.rows)),payload)
        self.assertEqual(d.discover(self.data,"long",self.rows,self.ask),10)
        self.assertEqual(len(self.data["parents"]),3)

    def test_thresholds_and_duplicates(self):
        self.reply["gruppi"][1]["video"] = [True,1,6,6,7,8,9,20]
        self.assertEqual(d.discover(self.data,"long",self.rows,self.ask),0)
        self.reply["gruppi"][0].update(categoria="SPORT",tema="Scácchi")
        self.assertEqual(d.discover(self.data,"short",self.rows,self.ask),5)
        self.assertEqual(len(self.data["parents"]),1)
        self.assertEqual(self.data["short"]["history"],{"1":5})

    def test_verify_cannot_expand(self):
        self.ask.side_effect = [self.reply,dict(gruppi=[dict(categoria="Scienza",tema="Fisica",video=list(range(1,8)))])]
        self.assertEqual(d.discover(self.data,"short",self.rows,self.ask),0)
        self.assertEqual(len(self.data["parents"]),1)

    def test_week_and_unchanged(self):
        self.ask.return_value = dict(gruppi=[])
        for day in (1,2,9):
            d.discover(self.data,"short",self.rows,self.ask,datetime(2026,12,day))
        self.ask.assert_called_once()

    def test_fail_closed(self):
        snapshot = dict(owner="example",authorized=True,learn=True,home=True,
                        history={"long":self.rows},long=["a"*11])
        with patch.object(service,"completion") as post:
            for override in (dict(owner="other"),dict(history={}),dict(authorized=False),dict(home=False)):
                self.assertEqual(service.update(self.data,snapshot | override,None),0)
            with self.assertRaises(RuntimeError):
                service.update(self.data,snapshot,None,Mock(side_effect=RuntimeError()))
            post.assert_not_called()
        with TemporaryDirectory() as folder:
            attempts = Path(folder)/"reviews.json"
            self.ask.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                d.discover(self.data,"long",self.rows,self.ask,attempts=attempts)
            self.assertEqual(d.discover(self.data,"long",self.rows,self.ask,attempts=attempts),0)
            self.ask.assert_called_once()
