"""Gameplay clock tests: delayed file writes, sample jitter and seeks."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import playback_clock as clock


class GameplayClockTests(unittest.TestCase):
    def test_partial_file_is_retried_and_never_replaces_valid_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "DanielGameplay.txt"
            path.write_text("playing=1\nmusic_seconds=2.5\n", encoding="utf-8")
            self.assertIsNone(clock.read_gameplay_sample(path, None))
            path.write_text("playing=1\nmusic_seconds=2.5\nrate=1.25\n", encoding="utf-8")
            stamp, sample = clock.read_gameplay_sample(path, None)
            self.assertEqual(sample, (2500, 1.25, True))
            self.assertIsNone(clock.read_gameplay_sample(path, stamp))
            for invalid in ("rate=nan\n", "rate=0\n", "rate=1", "rate=bad\n"):
                path.write_text("playing=1\nmusic_seconds=2.5\n" + invalid, encoding="utf-8")
                self.assertIsNone(clock.read_gameplay_sample(path, None))

    def test_gameplay_has_bounded_holdover_and_fresh_menu_takes_over(self):
        kwargs = dict(gameplay_active=True, gameplay_received=10,
                      gameplay_time=5000, gameplay_rate=1.25)
        sample = clock.select_bridge_clock(now=10.7, **kwargs)
        self.assertEqual(sample[0], "Gameplay")
        self.assertAlmostEqual(clock.aligned_cursor_ms(sample, 1.25), 4700)
        self.assertEqual(clock.select_bridge_clock(now=11.3, **kwargs)[0],
                         "No fresh sample")
        self.assertEqual(clock.select_bridge_clock(now=10.7, menu_received=10.6,
                                                  **kwargs)[0], "Menu/Preview")

    def test_receipt_jitter_is_slewed_and_rewind_is_immediate(self):
        cursor = clock.GameplayCursorClock()
        self.assertEqual(cursor.update(("Gameplay", 0, 1000, 1), 1, 10, "song"), 1000)
        self.assertAlmostEqual(cursor.update(("Gameplay", .1, 1000, 1), 1, 10.1, "song"), 1100)
        # A new sample is 80 ms behind extrapolation: don't move backward.
        pos = cursor.update(("Gameplay", 0, 1040, 1), 1, 10.12, "song")
        self.assertGreater(pos, 1100)
        self.assertLess(pos, 1120)
        self.assertEqual(cursor.update(("Gameplay", 0, 0, 1), 1, 10.2, "song"), 0)
        self.assertGreater(cursor.metrics()["max_sample_gap_ms"], 0)
        self.assertIsNone(cursor.update(("No fresh sample", None, None, None),
                                        1, 12, "song"))

    def test_repeated_stationary_gameplay_samples_stop_progress(self):
        cursor = clock.GameplayCursorClock()
        cursor.update(("Gameplay", 0, 2000, 1), 1, 10, "song")
        cursor.update(("Gameplay", 0, 2000, 1), 1, 10.1, "song")
        cursor.update(("Gameplay", 0, 2000, 1), 1, 10.2, "song")
        stopped = cursor.update(("Gameplay", 0, 2000, 1), 1, 10.3, "song")
        self.assertEqual(cursor.update(("Gameplay", 0, 2000, 1), 1, 10.4, "song"),
                         stopped)

    def test_pause_anchors_to_audio_and_resumes(self):
        cursor = clock.GameplayCursorClock()
        for t in (10, 10.1, 10.2, 10.3):
            position = cursor.update(("Gameplay", 0, 2500, 1.25), 1.25, t, "song")
        self.assertEqual(position, 2000)
        self.assertEqual(cursor.update(("Gameplay", 0.1, 2500, 1.25), 1.25, 10.4, "song"), 2000)
        self.assertEqual(cursor.update(("Gameplay", 0, 2625, 1.25), 1.25, 10.5, "song"), 2100)

    def test_new_selection_clears_metrics(self):
        cursor = clock.GameplayCursorClock()
        cursor.update(("Gameplay", 0, 1000, 1), 1, 10, "first")
        cursor.update(("Gameplay", .8, 1000, 1), 1, 10.8, "first")
        self.assertGreater(cursor.metrics()["max_sample_age_ms"], 700)
        cursor.update(("Menu/Preview", 0, 0, 1), 1, 11, "second")
        self.assertEqual(cursor.metrics(), {"max_tick_gap_ms": 0.0,
                                             "max_sample_gap_ms": 0.0,
                                             "max_sample_age_ms": 0.0})

    def test_preview_and_new_selection_are_not_slewed(self):
        cursor = clock.GameplayCursorClock()
        cursor.update(("Gameplay", 0, 2000, 1), 1, 10, "song")
        self.assertEqual(cursor.update(("Gameplay", 0, 100, 1), 1, 10.1, "other"), 100)
        self.assertEqual(cursor.update(("Menu/Preview", 0, 3000, 1), 1, 10.2, "other"), 3000)
        self.assertIsNone(cursor.update(("Gameplay", 0, 4000, 1.25), 1, 10.3, "other"))
