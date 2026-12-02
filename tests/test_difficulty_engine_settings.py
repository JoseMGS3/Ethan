"""Engine selector regression tests; safe to run without an Etterna GUI."""
import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import config_manager
import i18n


class DifficultyEngineSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "src" / "daniel_etterna.py").read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.settings = next(node for node in cls.tree.body
                            if isinstance(node, ast.FunctionDef)
                            and node.name == "open_settings")

    def test_xdc1_is_default_when_migrating_existing_settings(self):
        defaults = config_manager._merge_defaults({
            "config_version": 8, "nomenclature": "Images",
            "window_sizes": config_manager.DEFAULT_CONFIG["window_sizes"],
        })
        self.assertEqual(defaults["difficulty_engine"], "XDC1")
        self.assertNotIn("xdc1_column_layout", defaults)
        self.assertEqual(defaults["nomenclature"], "Default")
        self.assertIs(defaults["show_dan_images"], True)
        self.assertEqual(defaults["config_version"], 9)

    def test_engine_setting_is_persistent_and_validated(self):
        for name in ("Legacy", "XDC1"):
            with self.subTest(engine=name):
                merged = config_manager._merge_defaults({"difficulty_engine": name})
                self.assertEqual(merged["difficulty_engine"], name)
        for invalid in ("legacy", "xdc1", "", "unrecognized", None, 123):
            with self.subTest(invalid=invalid):
                merged = config_manager._merge_defaults({"difficulty_engine": invalid})
                self.assertEqual(merged["difficulty_engine"], "XDC1")

    def test_fresh_install_defaults_to_xdc1_and_saved_legacy_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(config_manager, "get_config_dir",
                              return_value=Path(directory)):
                self.assertEqual(config_manager.load_config()["difficulty_engine"], "XDC1")
                config_manager.save_config({"difficulty_engine": "Legacy"})
                self.assertEqual(config_manager.load_config()["difficulty_engine"], "Legacy")

    def test_retired_wasd_preference_is_ignored(self):
        for layout in ("standard", "wasd", None, "invalid"):
            self.assertNotIn("xdc1_column_layout", config_manager._merge_defaults({
                "difficulty_engine": "XDC1", "xdc1_column_layout": layout,
            }))

    def test_settings_roundtrip_preserves_custom_preferences(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(config_manager, "get_config_dir",
                              return_value=Path(directory)):
                chosen = config_manager._merge_defaults({
                    "difficulty_engine": "XDC1",
                    "xdc1_column_layout": "wasd",
                    "nomenclature": "MMA",
                    "show_dan_images": True,
                    "language": "es",
                })
                config_manager.save_config(chosen)
                reloaded = config_manager.load_config()
                self.assertEqual(reloaded["difficulty_engine"], "XDC1")
                self.assertNotIn("xdc1_column_layout", reloaded)
                self.assertEqual(reloaded["nomenclature"], "MMA")
                self.assertIs(reloaded["show_dan_images"], True)
                self.assertEqual(reloaded["language"], "es")

    def test_debug_preference_roundtrip_and_independent_checkbox(self):
        self.assertIs(config_manager._merge_defaults({})["debug_mode"], False)
        for invalid in ("true", 1, None):
            self.assertIs(config_manager._merge_defaults({"debug_mode": invalid})["debug_mode"], False)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(config_manager, "get_config_dir", return_value=Path(directory)):
                for value in (True, False):
                    config_manager.save_config({"debug_mode": value})
                    self.assertIs(config_manager.load_config()["debug_mode"], value)
        source = ast.get_source_segment(self.source, self.settings)
        self.assertLess(source.index("engine_panel.grid("), source.index("debug_check.grid("))
        self.assertLess(source.index("debug_check.grid("), source.index("credits_separator.grid("))
        self.assertIn('text=tr("debug_mode"), variable=debug_mode_var', source)
        self.assertIn('"debug_mode": bool(debug_mode_var.get())', source)
        self.assertIn("debug_diagnostics.set_enabled(", source)
        self.assertIn('APP_CONFIG.get("debug_mode", False)', self.source)

    def test_error_publication_preserves_message_and_rejects_stale_results(self):
        from unittest.mock import Mock
        method = next(node for node in self.tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_publish_calculation_error")
        env = {
            "connection_phase": "ready",
            "_calculation_snapshot": lambda: ("current",),
            "update_dan_text": Mock(),
        }
        exec(compile(ast.fix_missing_locations(ast.Module(
            body=[method], type_ignores=[])), "<error publication>", "exec"), env)
        publish = env["_publish_calculation_error"]
        detail = "ValueError: Unsupported chart format"
        publish(("old",), detail)
        env["update_dan_text"].assert_not_called()
        publish(("current",), detail)
        env["update_dan_text"].assert_called_once_with("Invalid Beatmap", detail)
        env["update_dan_text"].reset_mock()
        env["connection_phase"] = "connecting"
        publish(("current",), detail)
        env["update_dan_text"].assert_not_called()
        self.assertIn('_last_dan_label, _last_dan_numeric, _last_sr = "Invalid Beatmap", detail, None', self.source)
        self.assertIn("_draw_calculation_error(dan_numeric)", self.source)
        self.assertIn("messagebox.showerror(title, full_text, parent=root)", self.source)

    def test_accordion_after_keybinds_and_scrolling(self):
        source = ast.get_source_segment(self.source, self.settings)
        self.assertLess(source.index("restore_button = tk.Button"),
                        source.index("engine_panel = tk.Frame"))
        self.assertLess(source.index("engine_panel = tk.Frame"),
                        source.index("credits_separator = tk.Frame"))
        self.assertIn("engine_body.pack_forget()", source)
        self.assertIn("engine_body.pack(fill=", source)
        self.assertIn("engine_header = tk.Button(", source)
        self.assertIn('for option_index, engine_key in enumerate(("XDC1", "Legacy")):', source)
        self.assertNotIn("engine_description = tk.Label(", source)
        self.assertNotIn("engine_hint", source)
        self.assertNotIn('tr("engine_settings_hint")', source)
        self.assertNotIn("xdc1_layout_var", source)
        self.assertNotIn("xdc1_column_layout", source)
        self.assertNotIn("wasd", source)
        self.assertIn('if calculation_changed:', source)
        self.assertIn("general_canvas = tk.Canvas(", source)
        self.assertIn("general_scrollbar = tk.Scrollbar(", source)
        self.assertIn('command=_toggle_engine_section', source)
        self.assertIn('"difficulty_engine": engine_var.get()', source)
        self.assertIn('if engine_var.get() == "XDC1":', source)
        self.assertIn("xdc1_adapter.resolve_xdc1_binary()", source)
        self.assertIn('last_state = None', source)

    def test_runtime_engine_dispatch_uses_real_xdc1_without_replacing_legacy(self):
        source = self.source
        self.assertIn('APP_CONFIG.get("difficulty_engine", "XDC1")', source)
        self.assertIn('if difficulty_engine == "XDC1":', source)
        self.assertNotIn('column_layout=xdc1_column_layout,', source)
        self.assertNotIn('APP_CONFIG.get("xdc1_column_layout", "standard")', source)
        self.assertIn("etterna_xdc1_pipeline.analyze_etterna_chart(", source)
        self.assertIn("_gameplay_cursor_clock.update(", source)
        self.assertIn("def _calculation_snapshot():", source)
        self.assertIn("def _publish_calculation(state,", source)
        self.assertIn("def _publish_calculation_error(state, detail):", source)
        pipeline_source = (
            ROOT / "src" / "etterna_xdc1_pipeline.py"
        ).read_text(encoding="utf-8")
        self.assertIn("chart_loader.normalize_chart_notes(", pipeline_source)
        self.assertIn("chart_loader.rate_normalized_notes(", pipeline_source)
        self.assertIn("xdc1_adapter.analyze_notes(", pipeline_source)
        self.assertIn("algorithm.calculate_notes(", source)
        self.assertIn("def _get_xdc1_default_dan_from_diff(diff):", source)
        self.assertIn("nomenclature_manager.apply_nomenclature(", source)

    def _engine_dispatch_scope(self):
        from unittest.mock import Mock
        import time
        names = {"_calculate_chart_difficulty", "apply_etterna_rate"}
        methods = [
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef) and node.name in names
        ]
        env = {
            "time": time,
            "chart_loader": Mock(),
            "etterna_xdc1_pipeline": Mock(),
            "algorithm": Mock(),
        }
        exec(compile(ast.fix_missing_locations(
            ast.Module(body=methods, type_ignores=[]),
        ), "<engine dispatch>", "exec"), env)
        return env

    def test_xdc1_never_uses_legacy_parser_or_calculator(self):
        for fmt in ("sm", "ssc", "osu"):
            with self.subTest(format=fmt):
                env = self._engine_dispatch_scope()
                data = {"format": fmt}
                selected = {"warps": [(4, 4)]} if fmt != "osu" else None
                loader = env["chart_loader"]
                loader.convert_stepmania_chart.side_effect = NotImplementedError("WARPS")
                result = {"rating": 12, "times": [0, 1], "strain": [1, 2]}
                pipeline = env["etterna_xdc1_pipeline"]
                pipeline.analyze_etterna_chart.return_value = result
                output = env["_calculate_chart_difficulty"](
                    data, selected, 1.25, "XDC1", False,
                )
                pipeline.analyze_etterna_chart.assert_called_once_with(
                    data, selected, rate=1.25, include_long_notes=False,
                )
                loader.convert_stepmania_chart.assert_not_called()
                env["algorithm"].calculate_notes.assert_not_called()
                self.assertEqual(output[:5], (12, [0, 1], [1, 2], {}, result))
                self.assertGreaterEqual(output[5], 0)

    def test_legacy_preserves_float_timing_and_od(self):
        for fmt in ("sm", "ssc", "osu"):
            with self.subTest(format=fmt):
                env = self._engine_dispatch_scope()
                notes = [(0, 123.45), (1, 678.9)]
                data = {"format": fmt, "notes": notes, "od": 7}
                selected = {} if fmt != "osu" else None
                loader = env["chart_loader"]
                loader.convert_stepmania_chart.return_value = (notes, {})
                algo = env["algorithm"]
                algo.calculate_notes.return_value = (8, [0, 1], [1, 2], {})
                result = env["_calculate_chart_difficulty"](
                    data, selected, 1.25, "Legacy", False,
                )
                if fmt == "osu":
                    loader.convert_stepmania_chart.assert_not_called()
                else:
                    loader.convert_stepmania_chart.assert_called_once_with(data, selected)
                algo.calculate_notes.assert_called_once_with(
                    notes=[(col, ms / 1.25) for col, ms in notes],
                    keycount=4, mod="NM", od=7 if fmt == "osu" else 9,
                )
                env["etterna_xdc1_pipeline"].analyze_etterna_chart.assert_not_called()
                self.assertEqual(result[:5], (8, [0, 1], [1, 2], {}, None))

    def test_engine_errors_do_not_fall_back_to_the_other_engine(self):
        for engine in ("Legacy", "XDC1"):
            with self.subTest(engine=engine):
                env = self._engine_dispatch_scope()
                loader = env["chart_loader"]
                pipeline = env["etterna_xdc1_pipeline"]
                loader.convert_stepmania_chart.side_effect = NotImplementedError("Legacy WARPS")
                pipeline.analyze_etterna_chart.side_effect = NotImplementedError("XDC1 WARPS")
                with self.assertRaisesRegex(NotImplementedError, engine + " WARPS"):
                    env["_calculate_chart_difficulty"](
                        {"format": "ssc"}, {"warps": [(4, 4)]}, 1, engine, True,
                    )
                if engine == "XDC1":
                    loader.convert_stepmania_chart.assert_not_called()
                else:
                    pipeline.analyze_etterna_chart.assert_not_called()
                env["algorithm"].calculate_notes.assert_not_called()

    def test_calculation_loop_calls_the_isolated_dispatch(self):
        loop = next(node for node in self.tree.body
                    if isinstance(node, ast.FunctionDef)
                    and node.name == "calculation_loop")
        code = ast.get_source_segment(self.source, loop)
        self.assertIn("_calculate_chart_difficulty(", code)
        self.assertNotIn("convert_stepmania_chart(", code)
        self.assertNotIn("analyze_etterna_chart(", code)

    def test_chart_publication_rejects_outdated_bridge_snapshots(self):
        from unittest.mock import Mock
        method = next(node for node in self.tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_publish_calculation")
        mod = ast.fix_missing_locations(
            ast.Module(body=[method], type_ignores=[])
        )
        graph = Mock()
        update_dan_text = Mock()
        show = Mock()
        active_snapshot = ["song.ssc", "Hard", "12", "Selected",
                           "StepsType_Dance_Single", 1.25, "XDC1"]
        env = {
            "connection_phase": "ready",
            "_calculation_snapshot": lambda: tuple(active_snapshot),
            "graph": graph,
            "current_bar_color": "#ffffff",
            "current_mode": 2, "MODE_FULL": 2,
            "_show_graph_if_full": show,
            "update_dan_text": update_dan_text,
        }
        exec(compile(mod, "<guard>", "exec"), env)
        current = tuple(active_snapshot)
        env["_publish_calculation"](current, [0, 100], [0, 2],
                                    "Mid-Beta", 12.5)
        graph.set_data.assert_called_once()
        update_dan_text.assert_called_once_with("Mid-Beta", 12.5)
        graph.reset_mock()
        update_dan_text.reset_mock()
        # Etterna changes rate while the previous subprocess is running.
        active_snapshot[-2] = 1.5
        env["_publish_calculation"](current, [0, 100], [0, 2],
                                    "Mid-Beta", 12.5)
        graph.set_data.assert_not_called()
        update_dan_text.assert_not_called()
        # Losing the bridge also invalidates queued UI changes.
        env["connection_phase"] = "connecting"
        env["_publish_calculation"](tuple(active_snapshot),
                                    [0, 100], [0, 2], "Mid-Beta", 12.5)
        update_dan_text.assert_not_called()

    def test_cursor_does_not_advance_stale_graph_or_wrong_rate(self):
        from unittest.mock import Mock
        import playback_clock
        method = next(node for node in self.tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_update_etterna_cursor")
        state = ("song.ssc", "Hard", 10, "", "dance-single", 1.25, "XDC1", True, 0)
        current = list(state)
        clock = {"menu_time": 2000, "menu_rate": 1.25, "menu_received": 10.0}
        env = {
            "connection_phase": "ready", "_published_graph_state": state,
            "current_strain_data": ([0, 2000], [1, 2]),
            "_calculation_snapshot": lambda: tuple(current),
            "_bridge_clock_snapshot": lambda: clock,
            "playback_clock": playback_clock, "graph": Mock(),
            "_gameplay_cursor_clock": playback_clock.GameplayCursorClock(),
        }
        exec(compile(ast.fix_missing_locations(ast.Module(
            body=[method], type_ignores=[])), "<cursor guard>", "exec"), env)
        update = env["_update_etterna_cursor"]
        update(10.0)
        env["graph"].update_position.assert_called_once_with(1600.0, "NM")
        env["graph"].reset_mock()
        clock["menu_rate"] = 1.5
        update(10.0)
        env["graph"].update_position.assert_not_called()
        clock["menu_rate"] = 1.25
        current[5] = 1.5
        update(10.0)
        env["graph"].update_position.assert_not_called()
        current[5] = 1.25
        update(11.0)
        env["graph"].update_position.assert_not_called()
        current[8] = 1
        update(10.0)
        env["graph"].update_position.assert_not_called()

    def test_both_languages_have_correct_engines(self):
        self.assertEqual(i18n.t("difficulty_engine", "en"), "Engine")
        self.assertEqual(i18n.t("difficulty_engine", "es"), "Motor")
        for lang in ("en", "es"):
            for key in (
                "difficulty_engine", "engine_legacy", "engine_xdc1",
                "engine_legacy_description", "engine_xdc1_description",
                "engine_settings_hint", "engine_missing_message",
                "engine_missing_title", "xdc1_error",
                "debug_mode", "debug_mode_hint", "calculation_error_title",
            ):
                with self.subTest(lang=lang, key=key):
                    self.assertNotEqual(i18n.t(key, lang), key)
            self.assertEqual(i18n.t("engine_xdc1", lang), "XDC1")
            self.assertEqual(i18n.t("engine_legacy", lang), "Legacy")

    def test_xdc1_dan_mapper_follows_original_engine_boundaries(self):
        names = next(node for node in self.tree.body
                     if isinstance(node, ast.Assign)
                     and any(isinstance(t, ast.Name)
                             and t.id == "_XDC1_DAN_MEANS" for t in node.targets))
        mapper = next(node for node in self.tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_get_xdc1_default_dan_from_diff")
        unit = ast.fix_missing_locations(ast.Module(body=[names, mapper], type_ignores=[]))
        scope = {}
        exec(compile(unit, "<dan mapper test>", "exec"), scope)
        label, numeric = scope["_get_xdc1_default_dan_from_diff"](11.28)
        self.assertEqual((label, numeric), ("Mid-Alpha", 11.5))
        label, numeric = scope["_get_xdc1_default_dan_from_diff"](19.0)
        self.assertEqual((label, numeric), ("Mid-Iota", 19.5))
        label, numeric = scope["_get_xdc1_default_dan_from_diff"](19.60)
        self.assertEqual((label, numeric), ("Mid-Kappa", 20.5))
        label, numeric = scope["_get_xdc1_default_dan_from_diff"](-4.0)
        self.assertEqual(label, "<1st")


if __name__ == "__main__":
    unittest.main()
