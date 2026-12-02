"""Startup, shutdown and configuration robustness."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import config_manager
import playback_clock
import runtime_workers
import xdc1_adapter


class RuntimeLifecycleTests(unittest.TestCase):
    def test_cached_selection_requires_new_activity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "DanielBridge.txt"
            path.write_text("rate=1\n", encoding="utf-8")
            stamp = playback_clock.file_stamp(path)
            live = playback_clock.startup_selection_is_live
            self.assertFalse(live(path, stamp, 0, 0, False))
            self.assertFalse(live(path, stamp, 0, 10, False))
            self.assertTrue(live(path, stamp, 10, 0, False))
            self.assertTrue(live(path, stamp, 0, 10, True))
            self.assertTrue(live(path, None, 0, 0, False))
            self.assertTrue(path.exists())

    def test_workers_stop_and_never_publish_after_shutdown(self):
        group = runtime_workers.WorkerGroup()
        action = Mock()
        worker = group.start(lambda: group.stop_event.wait())
        group.post(action)
        group.drain(Mock())
        action.assert_called_once()
        group.post(action)
        group.stop_event.set()
        worker.join(1)
        self.assertFalse(group.alive())
        group.post(action)
        group.drain(Mock())
        action.assert_called_once()

    def test_cancellable_process_is_killed(self):
        stop = threading.Event()
        timer = threading.Timer(.25, stop.set)
        timer.start()
        try:
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                xdc1_adapter._run_cancellable(
                    [sys.executable, "-c", "import time; time.sleep(30)"],
                    "", 5, 0, stop)
        finally:
            timer.cancel()
            timer.join()

    def test_nonfinite_config_and_invalid_geometry(self):
        config = config_manager._merge_defaults({
            "config_version": float("inf"),
            "settings_window_size": {"width": float("inf"), "height": 720},
            "main_window_geometry": "999999x999999+0+0",
            "window_sizes": {"full": {"width": float("inf"), "height": 400}},
        })
        self.assertEqual(config["settings_window_size"], {"width": 680, "height": 720})
        self.assertEqual(config["main_window_geometry"], "")
        self.assertEqual(config["window_sizes"]["full"],
                         config_manager.DEFAULT_CONFIG["window_sizes"]["full"])
