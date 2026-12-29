"""Synthetic diagnostics fixtures. No network, Android device or user data."""

import json
import sys
import tempfile
from contextlib import chdir
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.diagnostics import android_monitor as android
from scripts.diagnostics.frame_stats import compare
from scripts.diagnostics.web_stats import summarize


def sample(t, frames, dropped=0):
    return {
        "type": "sample",
        "payload": dict(
            wall=t,
            t=t * 1.5,
            frames=frames,
            dropped=dropped,
            buf=3,
            lag=45 - t / 2,
            speed=1.5,
            h=720,
        ),
    }


def event(name, t, **values):
    return {"type": "event", "payload": dict(event=name, wall=t, **values)}


class WebStats(unittest.TestCase):
    def test_intervals_and_counters(self):
        data = [
            sample(0, 100, 10),
            event("waiting", 1),
            event("waiting", 1.25),
            event("playing", 2),
            event("waiting", 3, seeking=True),
            event("waiting", 4, paused=True),
            {"type": "segment", "payload": {"status": 503}},
            sample(6, 140, 12),
            {"type": "complete", "payload": True},
        ]
        stats = summarize(data)
        self.assertEqual(stats["presented"], 38)
        self.assertEqual(stats["dropped_percent"], 5)
        self.assertEqual(stats["effective_speed"], 1.5)
        self.assertEqual(stats["waiting_s"], 1)
        self.assertEqual(stats["waits"], 1)
        self.assertEqual(stats["http"], {503: 1})
        self.assertTrue(stats["complete"])

    def test_short_log_with_open_stall(self):
        stats = summarize([sample(0, 2), event("waiting", 0.5), sample(1, 2)])
        self.assertEqual(stats["waiting_s"], 0.5)
        self.assertIsNone(stats["min_buffer_after_5s"])
        self.assertIsNone(stats["dropped_percent"])
        self.assertFalse(stats["complete"])

    def test_refuse_missing_samples_resets_or_bad_timestamps(self):
        for other in (
            [],
            [sample(1, 0)],
            [sample(0, 3)],
            [sample(1, 3, 2)],
            [sample(float("nan"), 3)],
        ):
            with self.assertRaises(ValueError):
                summarize([sample(0, 2), *other])


class AndroidStats(unittest.TestCase):
    def test_capture_to_report_without_device_or_network(self):
        def dump(second):
            return (
                f"{second}.0 0\n---\n0 {second}000000000 0\n---\n"
                "package=cc.baldeddu.tv\nstate=PlaybackState {state=PLAYING\n"
                "description=private-title"
            )

        calls = ["SurfaceView[cc.baldeddu.tv/Main](BLAST)#1", dump(100), dump(101)]
        with (
            tempfile.TemporaryDirectory() as folder,
            chdir(folder),
            patch.object(
                sys, "argv", ["monitor", "device-test", "demo", "--seconds", "1"]
            ),
            patch.object(android, "shell", side_effect=calls),
            patch.object(android, "time") as clock,
        ):
            clock.monotonic.side_effect = [0, 0, 0, 1]
            android.main()
            text = Path("build/qa/live/demo.android.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("private-title", text)
            self.assertNotIn("device-test", text)
            data = compare([json.loads(line) for line in text.splitlines()])
            self.assertEqual(data["all"]["frames"], 2)

    def test_parse_only_target_session(self):
        raw = """100.00 80.0
---
16666666
0 100000000000 0
0 9223372036854775807 0
---
package=other
state=PlaybackState {state=PAUSED
package=cc.baldeddu.tv
state=PlaybackState {state=PLAYING
"""
        self.assertEqual(
            android.parse_snapshot(raw),
            dict(uptime=100, frames_ns=[100000000000], state="PLAYING"),
        )
        self.assertEqual(
            android.layer_name("SurfaceView[cc.baldeddu.tv/Main](BLAST)#1"),
            "SurfaceView[cc.baldeddu.tv/Main](BLAST)#1",
        )
        with self.assertRaises(ValueError):
            android.layer_name("SurfaceView[other/Main](BLAST)#2")

    @patch.object(android, "HTTPConnection")
    def test_only_selected_position(self, client):
        c = client.return_value
        response = c.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"aaaaaaaaaaa":[30,45,999]}'
        self.assertEqual(
            android.position(9999, "aaaaaaaaaaa"), dict(pos=30, duration=45, lag=15)
        )
        c.request.assert_called_once_with("GET", "/api/p/yt/pos?ids=aaaaaaaaaaa")
        c.close.assert_called_once()

    def setUp(self):
        self.rows = [
            dict(uptime=100, state="PLAYING", frames_ns=[99000000000, 100000000000]),
            dict(
                uptime=101,
                state="PAUSED",
                frames_ns=[100000000000, 100500000000, 101000000000],
                position={"lag": 4},
            ),
            dict(
                uptime=102,
                state="PLAYING",
                frames_ns=[101000000000, 101800000000, 102000000000],
            ),
        ]

    def test_deduplication_gaps_transitions_and_lag(self):
        data = compare(self.rows)["all"]
        self.assertEqual(data["frames"], 5)
        self.assertEqual(
            data["transitions"], [[0, "PLAYING"], [1, "PAUSED"], [2, "PLAYING"]]
        )
        self.assertEqual(data["lag_samples"], [[1, 4]])
        self.assertEqual(data["gaps_above_threshold"], 1)
        self.assertEqual(data["max_frame_gap_s"], 0.8)
        json.dumps(data, allow_nan=False)

    def test_windows_do_not_double_count_boundary(self):
        stats = compare(self.rows, [("one", 0, 1), ("two", 1, 2)])
        self.assertEqual(stats["one"]["frames"], 2)
        self.assertEqual(stats["two"]["frames"], 3)
        self.assertEqual(stats["two"]["lag_samples"], [[1, 4]])

    def test_reject_invalid_log(self):
        for rows in (
            [],
            self.rows[:1],
            self.rows[::-1],
            [dict(r, frames_ns=[]) for r in self.rows],
        ):
            with self.assertRaises(ValueError):
                compare(rows)
        with self.assertRaises(ValueError):
            compare(self.rows, [("bad", 2, 4)])
