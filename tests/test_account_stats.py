"""Private, temporary account statistics stores. No outgoing HTTP or real user data."""
import datetime as dt
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from test_server import ts


class AccountStatistics(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.clock = Mock(wraps=time)
        config = patch.multiple(ts, STATE=state.name, ACCOUNTS=True, PUBLIC_MODE=False,
                                GUESTS=False, time=self.clock)
        config.start()
        self.addCleanup(config.stop)
        user = patch.object(ts._req, "user", "alice", create=True)
        user.start()
        self.addCleanup(user.stop)
        self.at("2024-02-29")
        self.sequence = 0

    def at(self, day, hour=12):
        local = dt.datetime.fromisoformat(day).replace(hour=hour, tzinfo=ts._stats_zone())
        self.clock.time.return_value = int(local.timestamp())

    def send(self, *events, batch=None, device=None, name="Edge (Windows)"):
        if batch is None:
            self.sequence += 1
            batch = f"batch-{self.sequence:016d}"
        status, response = ts.account_stats_post({
            "account": ts._req.user, "batch": batch, "events": list(events),
            **({"device": device, "deviceName": name} if device else {}),
        })
        self.assertEqual(status, 200, response)
        self.assertEqual(response["account"], ts._req.user)
        self.assertTrue(response["ok"])
        return response

    def read(self, **params):
        status, response = ts.account_stats_get(params)
        self.assertEqual(status, 200, response)
        self.assertEqual(response["account"], ts._req.user)
        return response

    def toggle(self, enabled):
        status, response = ts.account_stats_post({"account": ts._req.user, "enabled": enabled})
        self.assertEqual(status, 200)
        control = self.read(control="1")
        self.assertEqual(response, dict(control, ok=True))
        self.assertEqual((control["enabled"], control["account"]), (enabled, ts._req.user))
        if not enabled:
            self.assertEqual(control, {"enabled": False, "account": ts._req.user})

    def test_reminder_uses_only_confirmed_total_across_devices_and_resets_at_midnight(self):
        def today(data):
            return data["today"], data["todaySeconds"]

        self.assertEqual(today(self.read(control="1")), ("2024-02-29", 0))
        event = {"kind": "video", "seconds": 25}
        for _ in range(2):
            self.assertEqual(today(self.send(event, batch="browser-retry-001", device="a" * 32)),
                             ("2024-02-29", 25))
        other = self.send({"kind": "music", "seconds": 45}, {"kind": "shorts", "seconds": 6},
                          device="b" * 32, name="Android")
        self.assertEqual(today(other), ("2024-02-29", 76))
        self.assertEqual(today(self.read(control="1", device="a" * 32)), today(other))
        self.assertEqual(self.read(period="today")["totals"]["seconds"], 76)
        ts._req.user = "bob"
        self.assertEqual(today(self.read(control="1")), ("2024-02-29", 0))
        ts._req.user = "alice"
        self.toggle(False)
        self.assertNotIn("todaySeconds", self.send(event))
        self.toggle(True)
        self.assertEqual(today(self.read(control="1")), today(other))
        self.at("2024-03-01", 0)
        self.assertEqual(today(self.read(control="1")), ("2024-03-01", 0))

    def test_guest_public_shared_and_invalid_profiles_cannot_read_or_write(self):
        for ts.ACCOUNTS, ts.PUBLIC_MODE, ts.GUESTS, ts._req.user in (
                (True, False, True, None), (True, False, False, None),
                (True, True, False, "alice"), (False, False, False, "alice"),
                (True, False, False, "../alice")):
            with self.subTest(user=ts._req.user, public=ts.PUBLIC_MODE, accounts=ts.ACCOUNTS):
                self.assertEqual(ts.account_stats_get({})[0], 403)
                self.assertEqual(ts.account_stats_get({"control": "1"})[0], 403)
                self.assertEqual(ts.account_stats_post({"account": ts._req.user, "enabled": True})[0], 403)
        self.assertEqual(os.listdir(ts.STATE), [])

    def test_empty_defaults_and_unrecognized_period(self):
        data = self.read()
        self.assertTrue(data["enabled"])
        self.assertEqual((data["period"], data["days"]), ("7d", 7))
        self.assertIsNone(data["since"])
        self.assertIsNone(data["recent"])
        self.assertFalse(any(data["totals"].values()))
        self.assertEqual(data["previous"], data["totals"])
        self.assertEqual(data["hours"], [0] * 24)
        self.assertEqual(data["weekdays"], [0] * 7)
        self.assertEqual(data["channels"], [])
        self.assertEqual(self.read(period="all")["days"], 1)
        self.assertEqual(ts.account_stats_get({"period": "unbounded"})[0], 400)

    def test_device_breakdown_preserves_unattributed_totals_and_sessions(self):
        pc, phone = "a" * 32, "b" * 32
        event = {"kind": "video", "views": 1, "seconds": 8, "channel": "UC" + "0" * 22, "name": "Demo"}
        self.send(event)  # legacy client
        self.assertEqual(self.read()["devices"], [])
        self.assertIsNone(self.read(device=pc)["since"])
        self.send(event, device=pc, batch="legacy-test-00001")
        self.send(event, device=pc, batch="legacy-test-00001")
        self.send(dict(event, seconds=17), device=phone, name="Android")
        self.send({"kind": "home", "shown": 1, "source": "related"}, device=pc)
        total, browser, mobile = self.read(), self.read(device=pc), self.read(device=phone)
        self.assertEqual([x["device"] for x in (total, browser, mobile)], ["", pc, phone])
        self.assertEqual(total["devices"], [{"id": phone, "name": "Android"}, {"id": pc, "name": "Edge (Windows)"}])
        for report, seconds, views in ((total, 33, 3), (browser, 8, 1), (mobile, 17, 1)):
            self.assertEqual(report["totals"]["seconds"], seconds)
            self.assertEqual(report["channels"][0]["seconds"], seconds)
            self.assertEqual(report["channels"][0]["views"], views)
            self.assertEqual(sum(report["hours"]), seconds)
            self.assertEqual(report["totals"]["sessions"], 1)
        self.assertEqual(browser["totals"]["related"], 1)
        self.assertEqual(mobile["totals"]["related"], 0)

    def test_device_privacy_scope_and_periods(self):
        device = "1" * 32
        self.toggle(False)
        self.send({"kind": "shorts", "seconds": 1}, device=device)
        self.assertEqual(self.read()["devices"], [])
        self.toggle(True)
        self.send({"kind": "shorts", "seconds": 5}, device=device)
        self.toggle(False)
        self.toggle(True)
        self.send({"kind": "video", "seconds": 5}, device=device)
        self.assertEqual(self.read(device=device)["totals"]["sessions"], 2)
        self.at("2024-03-01")
        self.send({"kind": "music", "seconds": 22}, device=device)
        daily = self.read(device=device, period="today")
        self.assertEqual(daily["previous"]["seconds"], 10)
        self.assertEqual(daily["totals"]["music"], 22)
        self.assertEqual(self.read(device=device, period="all")["totals"]["seconds"], 32)
        ts._req.user = "bob"
        self.assertEqual(self.read()["devices"], [])
        self.assertEqual(self.read(device=device)["totals"]["seconds"], 0)
        self.send({"kind": "video", "seconds": 11}, device=device, name="Desktop")
        ts._req.user = "alice"
        self.assertEqual(self.read(device=device, period="all")["totals"]["seconds"], 32)
        self.assertEqual(self.read()["devices"][0]["name"], "Edge (Windows)")

    def test_device_alias_uses_account_id_and_survives_new_batches(self):
        pc = "a" * 32
        body = {"account": "alice", "device": pc, "alias": "  Tablet di papà  "}
        self.assertEqual(ts.account_stats_post(body)[0], 404)
        event = {"kind": "video", "seconds": 2}
        self.send(event, device=pc)
        for bad in [None, 42, "a" * 49, "x\ny", "a\u202eb"]:
            self.assertEqual(ts.account_stats_post(dict(body, alias=bad))[0], 400)
        self.assertEqual(ts.account_stats_post(body)[0], 200)
        self.send(event, device=pc, name="Android")
        self.assertEqual(self.read()["devices"], [{"id": pc, "name": "Tablet di papà"}])
        self.assertEqual(self.read(device=pc)["totals"]["seconds"], 4)
        ts._req.user = "bob"
        self.assertEqual(ts.account_stats_post(body)[0], 403)
        self.assertEqual(ts.account_stats_post(dict(body, account="bob"))[0], 404)
        self.send(event, device=pc)
        self.assertEqual(self.read()["devices"][0]["name"], "Edge (Windows)")
        ts._req.user = "alice"
        self.assertEqual(ts.account_stats_post(dict(body, alias=""))[0], 200)
        self.assertEqual(self.read()["devices"][0]["name"], "Android")

    def test_top_only_counts_video_for_each_device_without_guessing_history(self):
        a, b = "UC" + "a"*22, "UC" + "b"*22
        phone, tablet = "1" * 32, "2" * 32
        video = dict(kind="video", seconds=20, channel=a, views=1)
        self.send(video, device=phone)
        with sqlite3.connect(os.path.join(ts._udir("alice"), "statistics.sqlite3")) as db:
            db.execute("DROP TABLE video_plays")
        self.assertEqual(self.read()["channels"], [])
        self.send(dict(video, kind="shorts", seconds=200), device=phone)
        self.send(dict(video, kind="music", channel=b), device=tablet)
        self.send(video, device=phone)
        self.send(video, device=tablet)
        self.send(video)
        self.assertEqual(self.read()["totals"]["seconds"], 300)
        self.assertEqual(self.read()["channels"], [dict(id=a, name=a, views=3, seconds=60, subscribed=False)])
        for device in [phone, tablet]:
            self.assertEqual(self.read(device=device)["channels"][0]["seconds"], 20)

    def test_device_validation(self):
        valid = dict(account="alice", batch="accepted-batch-id", events=[{"kind": "video", "seconds": 1}])
        for bad in (False, None, "../users", "a" * 33, "Z" * 32):
            self.assertEqual(ts.account_stats_get({"device": bad})[0], 400)
            self.assertEqual(ts.account_stats_post(dict(valid, device=bad, deviceName="Android"))[0], 400)
        for name in ("", " ", "<script>", "a" * 49, 5):
            self.assertEqual(ts.account_stats_post(dict(valid, device="a" * 32, deviceName=name))[0], 400)
        self.assertEqual(ts.account_stats_post(dict(valid, device="a" * 32))[0], 400)
        self.assertEqual(self.read()["devices"], [])

    def test_account_swap_rejects_stale_client_and_scopes_batch_ids(self):
        batch = "same-batch-00000001"
        self.send({"kind": "video", "seconds": 51}, batch=batch)
        self.toggle(False)
        ts._req.user = "bob"
        self.assertTrue(self.read()["enabled"])
        self.assertEqual(self.read(account="alice")["totals"]["seconds"], 0)
        self.assertEqual(ts.account_stats_post({"account": "alice", "enabled": True})[0], 403)
        self.assertEqual(ts.account_stats_post({"account": "alice", "batch": batch,
                                                "events": [{"kind": "music", "seconds": 9}]})[0], 403)
        self.send({"kind": "music", "seconds": 9}, batch=batch)
        self.assertEqual(self.read()["totals"]["seconds"], 9)
        ts._req.user = "alice"
        self.assertFalse(self.read()["enabled"])
        self.assertEqual(self.read()["totals"]["seconds"], 51)

    def test_switch_ignores_disabled_events_and_preserves_prior_totals(self):
        event = {"kind": "video", "seconds": 30, "views": 1}
        self.send(event)
        self.toggle(True)
        self.send(event)
        self.assertEqual(self.read()["totals"]["sessions"], 1)
        self.toggle(False)
        self.assertFalse(self.send(event)["enabled"])
        self.assertEqual(self.read()["totals"]["views"], 2)
        self.toggle(True)
        self.send(event)
        totals = self.read()["totals"]
        self.assertEqual((totals["views"], totals["seconds"], totals["sessions"]), (3, 90, 2))

    def test_atomic_validation_of_events_and_envelope(self):
        valid = {"kind": "video", "views": 1}
        body = {"account": "alice", "batch": "x" * 16, "events": [valid]}
        for bad in (None, {}, {"kind": "unknown"}, dict(valid, views=True), dict(valid, seconds=-1),
                    dict(valid, seconds=301), dict(valid, seconds=1.5), dict(valid, finished=2),
                    dict(valid, sponsor=36001), dict(valid, channel="bad"), dict(valid, name="a" * 121),
                    dict(valid, name="line\nbreak"), dict(valid, source="other"),
                    dict(valid, title="private"), dict(valid, id="abcdefghijk"),
                    dict(valid, device="phone"), {"kind": "home", "seconds": 1},
                    {"kind": "features", "views": 1}):
            with self.subTest(bad=bad):
                self.assertEqual(ts.account_stats_post(dict(body, events=[valid, bad]))[0], 400)
        for changes in ({"batch": "short"}, {"batch": "x" * 65}, {"batch": "a/" * 16},
                        {"events": []}, {"events": [valid] * 101}, {"events": "invalid"},
                        {"enabled": True}, {"token": "ignored"}):
            with self.subTest(changes=changes):
                self.assertEqual(ts.account_stats_post(dict(body, **changes))[0], 400)
        self.assertEqual(ts.account_stats_post({"account": "alice", "enabled": 1})[0], 400)
        self.assertEqual(self.read()["totals"]["views"], 0)
        # Rejected batches must not consume their idempotency key.
        self.send(*([valid] * 100), batch=body["batch"])
        self.assertEqual(self.read()["totals"]["views"], 100)

    def test_multiple_devices_retries_and_non_playback_metrics(self):
        events = [
            {"kind": "video", "seconds": 300, "views": 1, "finished": 1},
            {"kind": "home", "shown": 1, "opened": 1, "source": "subscriptions"},
            {"kind": "features", "attempts": 1, "images": 1, "titles": 1, "sponsor": 35},
        ]
        for _ in range(3):
            self.send(*events, batch="browser-retry-001")
        self.send({"kind": "music", "seconds": 90, "views": 1},
                  {"kind": "shorts", "seconds": 3, "views": 1, "skipped": 1},
                  {"kind": "home", "shown": 1, "source": "interests", "repeat": 1},
                  {"kind": "home", "opened": 1, "source": "explore"},
                  {"kind": "home", "shown": 1, "source": "discovery"},
                  {"kind": "home", "shown": 1, "source": "related"},
                  {"kind": "home", "shown": 1, "source": "explore"}, batch="android-new-0001")
        totals = self.read()["totals"]
        expected = dict(video=300, music=90, shorts=3, seconds=393, views=3, shortViews=1, skipped=1,
                        sessions=1, finished=1, attempts=1, titles=1, images=1, sponsor=35, shown=5,
                        opened=2, ignored=3, repeat=1, subscriptions=1, interests=1, discovery=1,
                        related=1, explore=1)
        self.assertEqual({key: totals[key] for key in expected}, expected)
        self.clock.time.return_value += 48 * 3600
        self.send(*events, batch="browser-retry-001")
        self.assertEqual(self.read()["totals"], totals)

    def test_session_gap_uses_playback_and_ignores_retries(self):
        now = self.clock.time.return_value
        self.send({"kind": "home", "shown": 1})
        self.assertEqual(self.read()["totals"]["sessions"], 0)
        self.send({"kind": "video", "views": 1})
        self.clock.time.return_value = now + 1799
        self.send({"kind": "music", "seconds": 30}, batch="same-audio-00001")
        self.assertEqual(self.read()["totals"]["sessions"], 1)
        self.clock.time.return_value += 900
        self.send({"kind": "features", "titles": 1})
        self.send({"kind": "music", "seconds": 30}, batch="same-audio-00001")
        self.clock.time.return_value += 900
        self.send({"kind": "shorts", "views": 1})
        self.assertEqual(self.read()["totals"]["sessions"], 2)

    def test_subscription_split_first_seen_and_top_channels(self):
        a, b = "UC" + "a" * 22, "UC" + "b" * 22
        self.at("2024-02-28")
        self.send({"kind": "video", "channel": a, "name": "First", "seconds": 30})
        ts.jsave(ts._ytlib_file(), {"subs": {a: {"name": "First"}}})
        self.at("2024-02-29")
        self.send({"kind": "video", "channel": a, "name": "Renamed", "seconds": 50, "views": 1},
                  {"kind": "music", "channel": a, "seconds": 15, "views": 1},
                  {"kind": "shorts", "channel": b, "seconds": 26, "views": 1},
                  {"kind": "video", "seconds": 10})
        data = self.read(period="today")
        totals = data["totals"]
        self.assertEqual((totals["channels"], totals["newChannels"]), (2, 1))
        self.assertEqual((totals["seconds"], totals["subscribedSeconds"], totals["otherSeconds"]), (101, 65, 26))
        self.assertEqual(data["channels"], [
            dict(id=a, name="Renamed", seconds=50, views=1, subscribed=True)])
        self.assertEqual(self.read(period="all")["totals"]["newChannels"], 2)
        self.send(*[{"kind": "video", "channel": f"UC{i:022d}", "seconds": 1} for i in range(30)])
        ranked = self.read()
        self.assertEqual(len(ranked["channels"]), 25)
        self.assertEqual(ranked["totals"]["channels"], 32)
        self.assertEqual(ranked["channels"][0]["id"], a)

    def test_calendar_periods_include_today_and_disjoint_previous_periods(self):
        days = ["2022-02-28", "2022-03-01", "2023-02-28", "2023-03-01", "2024-01-01", "2024-01-30",
                "2024-01-31", "2024-02-16", "2024-02-22", "2024-02-23", "2024-02-28", "2024-02-29"]
        for n, day in enumerate(days, start=1):
            self.at(day)
            self.send({"kind": "video", "seconds": n})
        for period, length, seconds, previous in (
                ("today", 1, 12, 11), ("7d", 7, 33, 17), ("30d", 30, 57, 11), ("12m", 366, 72, 5)):
            with self.subTest(period=period):
                data = self.read(period=period)
                self.assertEqual(data["days"], length)
                self.assertEqual(data["totals"]["seconds"], seconds)
                self.assertEqual(data["previous"]["seconds"], previous)
                self.assertEqual(sum(data["hours"]), seconds)
                self.assertEqual(sum(data["weekdays"]), seconds)
        history = self.read(period="all")
        self.assertEqual((history["since"], history["days"], history["totals"]["seconds"]),
                         (days[0], 732, 78))
        self.assertIsNone(history["previous"])
        self.at("2024-02-28")
        leap = self.read(period="12m")
        self.assertEqual(leap["days"], 366)
        self.assertEqual(leap["totals"]["seconds"], 63)
        self.assertEqual(leap["previous"]["seconds"], 3)

    def test_local_midnight_hour_and_weekday(self):
        self.at("2024-03-31", hour=23)
        self.send({"kind": "video", "seconds": 11})
        self.at("2024-04-01", hour=0)
        self.send({"kind": "music", "seconds": 13})
        today = self.read(period="today")
        self.assertEqual(today["previous"]["seconds"], 11)
        self.assertEqual(today["hours"][0], 13)
        self.assertEqual(today["weekdays"][0], 13)
        week = self.read()
        self.assertEqual(week["hours"][23], 11)
        self.assertEqual(week["weekdays"][6], 11)

    def test_recent_48_hours_are_separate_and_read_only(self):
        self.send({"kind": "video", "seconds": 14})
        self.assertIsNone(self.read()["recent"])
        hour = self.clock.time.return_value // 3600
        profile = ts._rec_initial(dict(ts._sh_load(), home=True), {})
        ts._personal_init(profile)["daily"] = {
            str(hour - 48): {"shown": 999, "authors": ["expired"]},
            str(hour - 47): {"shown": 4, "authors": ["a", "b"], "longComplete": 1},
            str(hour): {"shown": 2, "authors": ["b", "c"], "opened": 1},
        }
        ts.jsave(ts._shorts_file(), profile)
        original = Path(ts._shorts_file()).read_bytes()
        data = self.read(period="today")
        self.assertEqual(data["recent"], {"shown": 6, "opened": 1, "channels": 3, "longComplete": 1})
        self.assertEqual(data["totals"]["shown"], 0)
        self.assertIsNone(self.read(device="a" * 32)["recent"])
        self.assertEqual(Path(ts._shorts_file()).read_bytes(), original)
        ts._req.user = "bob"
        self.assertIsNone(self.read()["recent"])

    def test_concurrent_distinct_and_duplicate_writes_per_account(self):
        barrier = threading.Barrier(8, timeout=15)

        def writer(i):
            ts._req.user = "alice" if i < 4 else "bob"
            barrier.wait()
            # Each key is posted by two devices on each account.
            for j in range(3):
                self.send({"kind": "video", "seconds": 2, "views": 1}, batch=f"thread-{i % 2}-{j:016d}")

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(writer, range(8)))
        for ts._req.user in ("alice", "bob"):
            totals = self.read()["totals"]
            self.assertEqual((totals["views"], totals["seconds"], totals["sessions"]), (6, 12, 1))

    def test_unavailable_store_returns_retryable_status(self):
        with patch.object(ts, "_stats_db", side_effect=sqlite3.OperationalError("locked")):
            self.assertEqual(ts.account_stats_get({})[0], 503)
            self.assertEqual(ts.account_stats_post({"account": "alice", "enabled": False})[0], 503)
