"""Regressions for complete bridge reads, selection generations and UI publication."""
import ast
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import playback_clock

APP = ast.parse((ROOT / "src/daniel_etterna.py").read_text(encoding="utf-8"))


def scope_for(*names, **scope):
    nodes = [n for n in APP.body if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<app functions>", "exec"), scope)
    return scope


class BridgeRobustnessTests(unittest.TestCase):
    def test_menu_partial_write_is_not_consumed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "menu.txt"
            path.write_text("music_seconds=1.5\nsample_start=1\n", encoding="utf-8")
            self.assertIsNone(playback_clock.read_menu_sample(path, None))
            path.write_text("music_seconds=1.5\nsample_start=1\nrate=1.25\n", encoding="utf-8")
            stamp, sample = playback_clock.read_menu_sample(path, None)
            self.assertEqual(sample, (1500, 1000, 1.25))
            self.assertIsNone(playback_clock.read_menu_sample(path, stamp))
            path.write_text("music_seconds=nan\nsample_start=1\nrate=1\n", encoding="utf-8")
            self.assertIsNone(playback_clock.read_menu_sample(path, None))

    def test_selection_requires_complete_v4_but_accepts_older_bridge(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selection.txt"
            basic = "step_file=Songs/P/a.sm\ndifficulty=Hard\nmeter=10\nrate=1\n"
            path.write_text(basic, encoding="utf-8")
            self.assertEqual(playback_clock.read_selection_sample(path)["meter"], "10")
            path.write_text("bridge_version=4\n" + basic, encoding="utf-8")
            self.assertIsNone(playback_clock.read_selection_sample(path))
            remaining = ("description=\nstepstype=dance-single\n"
                         + "".join("msd_" + k + "=0\n" for k in (
                             "overall", "stream", "jumpstream", "handstream",
                             "stamina", "jackspeed", "chordjack", "technical")))
            path.write_text("bridge_version=4\n" + basic + remaining, encoding="utf-8")
            self.assertEqual(playback_clock.read_selection_sample(path)["stepstype"], "dance-single")

    def test_late_snapshot_uses_same_monotonic_reference(self):
        snapshot = dict(gameplay_active=True, gameplay_received=10.01,
                        gameplay_time=2000, gameplay_rate=1)
        now = playback_clock.clock_reference_time(10.0, snapshot)
        sample = playback_clock.select_bridge_clock(now=now, **snapshot)
        self.assertEqual(sample, ("Gameplay", 0.0, 2000, 1))

    def test_disconnect_reconnect_and_old_root_results(self):
        pipeline = Mock()
        pipeline.normalize_bridge_rate.side_effect = float
        env = scope_for("_apply_bridge_selection", "_calculation_snapshot",
                        "_publish_calculation", "_publish_calculation_error",
                        lock=threading.Lock(), bridge_config_revision=2,
                        _selection_revision=0, _ln_toggle_revision=0,
                        APP_CONFIG={"difficulty_engine": "XDC1"},
                        connection_phase="connecting", current_map=None,
                        etterna_xdc1_pipeline=pipeline, _clear_normal_ui=Mock(),
                        _clear_connection_screen=Mock(), _draw_connection_screen=Mock(),
                        update_dan_text=Mock(), graph=Mock(),
                        current_bar_color="#fff", current_mode=2, MODE_FULL=2,
                        _show_graph_if_full=Mock())
        accept, snapshot = env["_apply_bridge_selection"], env["_calculation_snapshot"]
        fields = dict(difficulty="Hard", meter="10", rate="1")
        accept(2, "ready", "a.sm", fields)
        old = snapshot()
        accept(2, "connecting")
        self.assertIsNone(env["current_map"])
        accept(2, "ready", "a.sm", fields)
        new = snapshot()
        self.assertNotEqual(old, new)
        accept(1, "ready", "old-root.sm", fields)
        self.assertEqual(snapshot(), new)
        publish = env["_publish_calculation"]
        publish(old, [0, 1], [1, 2], "old", 1, {"overall": 1}, 1)
        env["graph"].set_data.assert_not_called()
        publish(new, [0, 2], [2, 3], "new", 2, {"overall": 2}, 2)
        self.assertEqual(env["current_strain_data"], ([0, 2], [2, 3]))
        self.assertEqual(env["current_msd_data"], {"overall": 2})
        self.assertEqual(env["_last_sr"], 2)
        env["_publish_calculation_error"](old, "stale error")
        self.assertEqual(env["_last_sr"], 2)
        env["_publish_calculation_error"](new, "valid error")
        self.assertIsNone(env["current_strain_data"])
        self.assertIsNone(env["current_msd_data"])
        self.assertIsNone(env["_last_sr"])
