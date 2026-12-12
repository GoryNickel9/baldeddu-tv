from test_formats import FormatTests as _Base
import random
from pathlib import Path
import unittest
from collections import Counter
from unittest.mock import patch


class MixTests(unittest.TestCase):
    setUp = _Base.setUp
    profile = _Base.profile

    def pool(self):
        s = self.s
        items = []
        for i in range(120):
            kind = i % 5
            v = dict(
                id=str(i).zfill(11),
                title="pasta" if kind == 3 else "music",
                authorId="UC" + str(i).zfill(22),
                published=100,
            )
            items.append(s._home_item(v, ("chan", "sub", "rel", "trend", "trend")[kind]))
        sub = {v["authorId"] for v in items if v["src"] == "sub"}
        self.lib.update(subs=sub, hist=[])
        view = s._home_view(self.lib)
        view["mix"] = s.HOME_MIX_DEFAULT.copy()
        return view, items

    def rank(self, view, items, n=20):
        return self.s.home_rank(self.profile("long"), view, [items], n, now=200, rnd=random.Random(44))

    def test_exact_and_dedup(self):
        view, items = self.pool()
        items[1]["live"] = True
        out = self.rank(view, items + [items[7], items[3]], 40)
        self.assertEqual(len({v["id"] for v in out}), len(out))
        self.assertEqual(out[0]["id"], items[1]["id"])
        for base in (0, 20):
            self.assertEqual(
                Counter(v["mixSource"] for v in out[base : base + 20]), {k: v // 5 for k, v in view["mix"].items()}
            )
        self.assertTrue(view["subs"].issubset({v["authorId"] for v in out}))

    def test_all_weight_shapes(self):
        view, items = self.pool()
        rng = random.Random(79)
        for i in range(60):
            counts = Counter(rng.choices(list(view["mix"]), k=20))
            view["mix"] = {k: 5 * counts[k] for k in view["mix"]}
            out = self.rank(view, items)
            self.assertEqual(Counter(v["mixSource"] for v in out[:20]), counts)

    def test_missing_lanes_and_zero(self):
        view, items = self.pool()
        view["mix"].update(related=0, interests=55)
        subset = [v for v in items if v["src"] in ("rel", "trend")]
        out = self.rank(view, subset)
        self.assertEqual(len(out), 20)
        self.assertFalse(any(v["src"] == "rel" for v in out))
        self.assertEqual(self.rank(view, []), [])

    def test_mix_avoids_repeats(self):
        view, items = self.pool()
        for v in items[0::10]:
            v["authorId"] = self.alt
        ranked = self.rank(view, items)
        self.assertEqual(sum(v["authorId"] == self.alt for v in ranked[:20]), 1)

    def test_archive_only_ids_filtered_before_allocation(self):
        s = self.s
        view, items = self.pool()
        ids = [items[i]["id"] for i in (0, 5, 6)]
        s._takeout_index(add=ids)
        self.lib["pos"][ids[1]] = [30, 240]
        items[6]["live"] = True
        s._mix_filter(self.lib, view, [items])
        self.assertEqual(view["skip"], {ids[0], ids[2]})  # live replays count, partial resumes do not

    def test_resume_and_history(self):
        s = self.s
        view, items = self.pool()
        items[1]["live"] = True
        items[6]["upcoming"] = True
        self.lib["pos"][items[2]["id"]] = [30, 100]
        self.lib["hist"] = [items[i] for i in (0, 1, 2, 3, 6)]
        s._mix_filter(self.lib, view, [items])
        self.assertEqual(view["skip"], {items[i]["id"] for i in (0, 1, 3, 6)})
        self.assertNotIn(items[2]["id"], view["skip"])
        self.assertNotIn(items[5]["id"], view["skip"])
        view["blocked"].add(items[4]["authorId"])
        out = self.rank(view, items)
        self.assertFalse(any(v["id"] in view["skip"] or v["authorId"] in view["blocked"] for v in out))

    def test_persistence_reset_and_isolation(self):
        s = self.s
        init = s.rec_get()[1]
        self.assertTrue(init["mixEnabled"])
        new = dict(init["homeMix"], interests=40, subscriptions=20)
        before = self.profile("short")["ch"]
        self.assertEqual(s.rec_set({"homeMix": new, "mixEnabled": False})[0], 200)
        self.assertFalse(s.rec_get()[1]["mixEnabled"])
        self.assertEqual(self.profile("short")["ch"], before)
        s.rec_reset()
        self.assertEqual(s.rec_get()[1]["homeMix"], new)
        s._req.user = "other"
        self.assertNotIn("homeMix", s.rec_get()[1])
        self.assertEqual(s.rec_set({"homeMix": new})[0], 409)

    def test_invalid_is_atomic(self):
        s = self.s
        path = Path(s._shorts_file())
        raw = path.read_bytes()
        valid = s.HOME_MIX_DEFAULT
        for bad in (
            None,
            [],
            {},
            dict(valid, explore=True),
            dict(valid, related=-5, interests=60),
            dict(valid, explore=4, discovery=16),
            dict(valid, interests=33.5),
            dict(valid, tmp=0),
            dict(valid, related=0),
            dict(valid, interests=1000),
        ):
            self.assertEqual(s.rec_set({"homeMix": bad, "home": False})[0], 400)
            self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(s.rec_set({"mixEnabled": 1})[0], 400)

    def test_home_integration(self):
        s = self.s
        view, items = self.pool()
        with (
            patch.object(s, "home_candidates", return_value=[items]),
            patch.object(s, "_yt_load", return_value=self.lib),
            patch.object(s, "ytlib_query", return_value={"items": []}),
        ):
            before = s.shorts_rank(self.profile("short"), items, 20, rnd=random.Random(777))
            status, body = s.home_next({"n": 20})
            self.assertEqual(status, 200)
            self.assertIn("mixSource", body["items"][0])
            self.assertEqual(s.rec_set({"mixEnabled": False})[0], 200)
            self.assertNotIn("mixSource", s.home_next({"n": 20})[1]["items"][0])
            self.assertEqual(before, s.shorts_rank(self.profile("short"), items, 20, rnd=random.Random(777)))


del _Base
