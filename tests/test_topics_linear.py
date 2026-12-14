import base64
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import topics_service as service
from scripts.topics_linear import approve, fold
from server.parts.topic_local import _linear_load, _topic_local


class LinearTests(unittest.TestCase):
    def setUp(self):
        self.model = dict(enabled=True, kind="long", classes=["1","2","3"],
                          vocab={"w:chess":0,"w:opening":1}, idf=[1,1], bias=[0,0,0],
                          weights=base64.b64encode(struct.pack("<6f",6,0,0,6,0,0)).decode())
        self.rules = {"w:chess":["1",6,6],"w:opening":["1",7,7]}

    def load(self):
        raw = json.dumps(dict(owner="example",version=1,long=self.model,short={"enabled":False})).encode()
        catalog = dict(owner="example",parents=dict.fromkeys(self.model["classes"]),
                       linear=hashlib.sha256(raw).hexdigest())
        self.assertFalse(_linear_load(raw+b"x",catalog))
        self.assertFalse(_linear_load(raw,catalog | dict(owner="other")))
        return _linear_load(raw,catalog)

    def test_selective_decision_and_veto(self):
        model = self.load()["long"]
        self.assertIsNone(_topic_local(self.rules,"chess opening",""))
        self.assertEqual(_topic_local(self.rules,"chess opening","",model),"1")
        self.assertIsNone(_topic_local(self.rules,"chess","",model))
        self.rules["c:club"] = ["1",5,5]
        self.assertEqual(_topic_local(self.rules,"chess opening","Club"),"1")
        model["bias"][2] = 15
        self.assertIsNone(_topic_local(self.rules,"chess opening","Club",model))
        self.rules["w:opening"][0] = "2"
        self.assertIsNone(_topic_local(self.rules,"chess opening","Club",model))

    def test_gate_and_integrity(self):
        self.assertEqual(fold("THE title"),fold("the   title"))
        self.assertFalse(approve("short",[200,190],[220,208]))
        self.assertFalse(approve("long",[100,89],[100,90]))
        self.assertTrue(approve("long",[100,91],[110,102]))
        self.model["enabled"] = False
        self.assertFalse(self.load())
        self.model.update(enabled=True,weights="")
        with self.assertRaises(ValueError):
            self.load()

    def test_only_teacher_labels_and_no_profile_changes(self):
        data = dict(owner="example",preview=True,parents={"1":"c"},long=dict(
            ids={"watched":"1","local":"1"},confirmed={"watched":True},
            predicted={"unseen":"1","unknown":""},seedIds={},history={"1":12}),
            short=dict(ids={},seedIds={},predicted={}))
        pair = ["Video","Channel"]
        state = dict(owner="example",learn=True,home=True,authorized=True,
                     history={"long":{"watched":pair,"local":pair}},
                     candidates={"long":{"unseen":pair,"unknown":pair}})
        before = json.dumps(data)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"training.json"
            self.assertIsNone(service.collect_examples(data,state | dict(authorized=False),path))
            self.assertFalse(path.exists())
            for _ in range(2):
                self.assertEqual(service.collect_examples(data,state,path),2)
            doc = json.loads(path.read_bytes())
            self.assertEqual(set(doc["long"]),{"unseen","watched"})
            self.assertEqual(doc["short"],{})
        self.assertEqual(before,json.dumps(data))
