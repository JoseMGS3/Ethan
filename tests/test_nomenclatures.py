"""Regression tests for Default, MMA and --/++ nomenclatures."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import config_manager
import nomenclature_manager as names


class NomenclatureTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.folder = Path(self.tempdir.name)
        patcher = patch.object(config_manager, "get_config_dir", return_value=self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_installs_two_editable_json_files(self):
        self.assertEqual(names.available_names()[:2], ["Default", "MMA"])
        self.assertTrue((self.folder / "nomenclatures" / "Default.json").is_file())
        self.assertTrue((self.folder / "nomenclatures" / "MMA.json").is_file())

    def test_signs_profile_is_installed_and_listed_by_display_name(self):
        self.assertEqual(names.available_names()[:3], ["Default", "MMA", "--/++"])
        saved = self.folder / "nomenclatures" / "PlusMinus.json"
        self.assertTrue(saved.is_file())
        self.assertEqual(names.load_profile("--/++")["name"], "--/++")
        # A slash in the label must not create a nested directory.
        self.assertFalse((self.folder / "nomenclatures" / "--").exists())

    def test_signs_five_tiers_without_numeric_shift(self):
        examples = [
            (9.0, ("9--", 9.0)),
            (9.1, ("9--", 9.1)),
            (9.2, ("9-", 9.2)),
            (9.3, ("9-", 9.3)),
            (9.4, ("9", 9.4)),
            (9.5, ("9", 9.5)),
            (9.6, ("9+", 9.6)),
            (9.7, ("9+", 9.7)),
            (9.8, ("9++", 9.8)),
            (9.9, ("9++", 9.9)),
            (10.0, ("10--", 10.0)),
            (11.1, ("Alpha--", 11.1)),
            (11.5, ("Alpha", 11.5)),
            (11.8, ("Alpha++", 11.8)),
            (16.8, ("Emik Zeta++", 16.8)),
            (17.5, ("Thaumiel Eta", 17.5)),
            (18.6, ("CloverWisp Theta+", 18.6)),
        ]
        for value, expected in examples:
            with self.subTest(value=value):
                self.assertEqual(
                    names.apply_nomenclature("Low-9th", value, "--/++"),
                    expected,
                )

    def test_signs_does_not_invent_unsupported_dans(self):
        self.assertEqual(
            names.apply_nomenclature("<1st", 0.0, "--/++"),
            ("<1st", 0.0),
        )
        self.assertEqual(
            names.apply_nomenclature("? ? ? ? ?", "N/A", "--/++"),
            ("? ? ? ? ?", "N/A"),
        )

    def test_signs_files_preserve_user_edits(self):
        names.ensure_builtin_files()
        path = self.folder / "nomenclatures" / "PlusMinus.json"
        source = path.read_text(encoding="utf-8")
        updated = source.replace('"Alpha"', '"Custom Alpha"')
        path.write_text(updated, encoding="utf-8")
        names.ensure_builtin_files()
        self.assertEqual(path.read_text(encoding="utf-8"), updated)
        self.assertEqual(
            names.apply_nomenclature("Mid-Alpha", 11.8, "--/++"),
            ("Custom Alpha++", 11.8),
        )

    def test_retired_profiles_are_not_installed_or_listed(self):
        self.assertEqual(names.available_names(), ["Default", "MMA", "--/++"])
        self.assertTrue(names.images_dir().is_dir())
        for retired in ("Images", "Mania tracker"):
            path = self.folder / "nomenclatures" / (retired + ".json")
            self.assertFalse(path.exists())
            path.write_text("{}", encoding="utf-8")
            self.assertNotIn(retired, names.available_names())
            self.assertTrue(path.exists())
        self.assertEqual(names.load_profile("Images")["id"], "Default")
        self.assertEqual(names.load_profile("Mania tracker")["id"], "MMA")

    def test_images_expected_asset_filename_for_all_five_levels(self):
        cases = {
            1.01: "1-low.svg", 10.1: "10-low.svg",
            10.3: "10-mid-low.svg", 10.5: "10.svg",
            10.7: "10-mid-high.svg", 10.8: "10-high.svg",
            11.14: "alpha-low.webp", 11.3: "alpha-mid-low.webp",
            11.5: "alpha.webp", 11.7: "alpha-mid-high.webp",
            11.8: "alpha-high.webp", 12.08: "beta-low.webp",
            16.7: "zeta-mid-high.webp", 17.9: "eta-high.webp",
            18.4: "theta.webp", 20.8: "kappa-high.webp",
        }
        for dp, wanted in cases.items():
            with self.subTest(dp=dp):
                self.assertEqual(names.image_asset_filename(dp), wanted)
        for dp in (None, float("nan"), float("inf"), -1, 0.5, 21, "12.0", True):
            self.assertIsNone(names.image_asset_filename(dp))

    def test_images_local_upload_folder_is_used(self):
        names.ensure_builtin_files()
        with patch.object(names, "image_asset_directories",
                          return_value=(names.images_dir(),)):
            self.assertIsNone(names.image_asset_path(12.08))
            path = names.images_dir() / "beta-low.webp"
            path.write_bytes(b"example")
            self.assertEqual(names.image_asset_path(12.08), path)

    def test_numeric_svg_prefers_prebuilt_png_on_windows(self):
        names.ensure_builtin_files()
        folder = names.images_dir()
        with patch.object(names, "image_asset_directories",
                          return_value=(folder,)):
            svg = folder / "10-high.svg"
            png = folder / "10-high.png"
            svg.write_text("<svg/>", encoding="utf-8")
            self.assertEqual(names.image_asset_path(10.8), svg)
            png.write_bytes(b"PNG placeholder")
            self.assertEqual(names.image_asset_path(10.8), png)
            self.assertEqual(names.image_asset_filename(10.8), "10-high.svg")
            self.assertEqual(names.image_asset_status(), (1, 100))

    def test_images_status_counts_expected_files(self):
        names.ensure_builtin_files()
        with patch.object(names, "image_asset_directories",
                          return_value=(names.images_dir(),)):
            self.assertEqual(names.image_asset_status(), (0, 100))
            (names.images_dir() / "beta-low.webp").write_bytes(b"x")
            (names.images_dir() / "10.svg").write_text("<svg/>")
            (names.images_dir() / "unrelated.png").write_bytes(b"x")
            self.assertEqual(names.image_asset_status(), (2, 100))

    def test_images_executable_and_checkout_search_paths(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(self.folder / "dist" / "DanielEtterna.exe")
        ), patch.object(
            sys, "_MEIPASS", str(self.folder / "bundle"), create=True
        ):
            dirs = names.image_asset_directories()
            self.assertEqual(dirs[0], names.images_dir().resolve())
            self.assertIn(
                (self.folder / "dist" / "nomenclatures" / "images").resolve(), dirs
            )
            self.assertIn(
                (self.folder / "src" / "nomenclatures" / "images").resolve(), dirs
            )
            self.assertIn(
                (self.folder / "bundle" / "nomenclatures" / "images").resolve(), dirs
            )

    def test_mma_and_other_profiles_do_not_change(self):
        self.assertEqual(
            names.apply_nomenclature("Low-Alpha", 11.14, "MMA"),
            ("Alpha mid/high", 11.14),
        )
        self.assertEqual(
            names.apply_nomenclature("Low-Beta", 12.0, "MMA"),
            ("Beta mid", 12.0),
        )
        self.assertEqual(
            names.apply_nomenclature("Low-Alpha", 11.14, "Default"),
            ("Low-Alpha", 11.14),
        )
        self.assertEqual(
            names.apply_nomenclature("Low-Alpha", 11.14, "--/++"),
            ("Alpha--", 11.14),
        )

    def test_retired_profile_config_migration(self):
        images = config_manager._merge_defaults({"nomenclature": "Images"})
        self.assertEqual(images["nomenclature"], "Default")
        self.assertIs(images["show_dan_images"], True)
        mania = config_manager._merge_defaults({"nomenclature": "Mania tracker"})
        self.assertEqual(mania["nomenclature"], "MMA")
        self.assertIs(mania["show_dan_images"], False)

    def test_default_never_changes_legacy_labels_or_numbers(self):
        for label, numeric in [
            ("Low-Alpha", 11.0),
            ("Mid-Alpha", 11.5),
            ("High-Alpha", 11.99),
            ("Low-1st", 1.01),
            ("<1st", 0.0),
            ("? ? ? ? ?", "N/A"),
        ]:
            self.assertEqual(names.apply_nomenclature(label, numeric, "Default"),
                             (label, numeric))

    def test_mma_uses_dan_centers_without_changing_numeric_dp(self):
        examples = [
            (10.5, ("Alpha low", 10.5)),
            (10.7, ("Alpha mid/low", 10.7)),
            (10.9, ("Alpha mid", 10.9)),
            (11.0, ("Alpha mid", 11.0)),
            (11.14, ("Alpha mid/high", 11.14)),
            (11.2, ("Alpha mid/high", 11.2)),
            (11.4, ("Alpha high", 11.4)),
            (11.5, ("Beta low", 11.5)),
            (11.7, ("Beta mid/low", 11.7)),
            (11.9, ("Beta mid", 11.9)),
            (12.0, ("Beta mid", 12.0)),
            (12.08, ("Beta mid", 12.08)),
            (12.2, ("Beta mid/high", 12.2)),
            (12.4, ("Beta high", 12.4)),
            (16.0, ("Emik Zeta mid", 16.0)),
            (17.0, ("Thaumiel Eta mid", 17.0)),
            (18.0, ("CloverWisp Theta mid", 18.0)),
        ]
        for default_numeric, expected in examples:
            with self.subTest(default_numeric=default_numeric):
                actual = names.apply_nomenclature("Mid-Alpha", default_numeric, "MMA")
                self.assertEqual(actual, expected)

    def test_mma_does_not_fabricate_out_of_range_ratings(self):
        self.assertEqual(
            names.apply_nomenclature("? ? ? ? ?", "N/A", "MMA"),
            ("? ? ? ? ?", "N/A"),
        )
        self.assertEqual(
            names.apply_nomenclature("<1st", 0.0, "MMA"),
            ("<1st", 0.0),
        )

    def test_old_mma_json_is_upgraded_in_memory_without_overwrite(self):
        names.ensure_builtin_files()
        path = self.folder / "nomenclatures" / "MMA.json"
        old_text = path.read_text(encoding="utf-8")
        old_text = old_text.replace('"numeric_offset": 0', '"numeric_offset": -0.5')
        old_text = old_text.replace('"Beta"', '"Custom Beta"')
        path.write_text(old_text, encoding="utf-8")

        self.assertEqual(
            names.apply_nomenclature("Mid-Beta", 12.0, "MMA"),
            ("Custom Beta mid", 12.0),
        )
        self.assertEqual(names.load_profile("MMA")["numeric_offset"], 0)
        self.assertEqual(path.read_text(encoding="utf-8"), old_text)

    def test_profiles_survive_reinitialization_and_user_edits(self):
        names.ensure_builtin_files()
        mma_file = self.folder / "nomenclatures" / "MMA.json"
        original = mma_file.read_text(encoding="utf-8")
        edited = original.replace('"Emik Zeta"', '"Custom Zeta"')
        mma_file.write_text(edited, encoding="utf-8")
        names.ensure_builtin_files()
        self.assertEqual(mma_file.read_text(encoding="utf-8"), edited)
        self.assertEqual(
            names.apply_nomenclature("Mid-Zeta", 16.0, "MMA"),
            ("Custom Zeta mid", 16.0),
        )

    def test_corrupt_file_falls_back_without_crashing(self):
        names.ensure_builtin_files()
        (self.folder / "nomenclatures" / "MMA.json").write_text("{", encoding="utf-8")
        self.assertEqual(
            names.apply_nomenclature("Low-Alpha", 11.0, "MMA"),
            ("Alpha mid", 11.0),
        )

    def test_config_roundtrip_preserves_selected_nomenclature(self):
        with patch.object(config_manager, "get_config_path",
                          return_value=self.folder / "config.json"):
            for selected in ("Default", "MMA", "--/++", "Custom"):
                for show in (True, False):
                    cfg = config_manager._merge_defaults({
                        "nomenclature": selected, "show_dan_images": show,
                    })
                    self.assertEqual(cfg["nomenclature"], selected)
                    config_manager.save_config(cfg)
                    reloaded = config_manager.load_config()
                    self.assertEqual(reloaded["nomenclature"], selected)
                    self.assertIs(reloaded["show_dan_images"], show)

    def test_images_follow_selected_nomenclature_without_changing_dp(self):
        for selected, expected in (
            ("Default", "gamma.webp"),
            ("MMA", "gamma-high.webp"),
            ("--/++", "gamma-mid-low.webp"),
        ):
            label, dp = names.apply_nomenclature("Mid-Gamma", 13.37, selected)
            self.assertEqual(dp, 13.37)
            self.assertEqual(names.image_asset_filename(dp, selected, label), expected)
        self.assertEqual(names.image_asset_filename(14.25, "Default", "Low-Delta"),
                         "delta-mid-low.webp")
        self.assertEqual(names.image_asset_filename(14.25, "--/++", "Delta-"),
                         "delta-mid-low.webp")
        self.assertEqual(names.image_asset_filename(15.0, "Default", "High-Delta"),
                         "delta-mid-high.webp")
        # Custom profiles use their own rank offset and tier classification.
        names.ensure_builtin_files()
        custom = self.folder / "nomenclatures" / "Custom.json"
        template = self.folder / "nomenclatures" / "MMA.json"
        custom.write_text(template.read_text(encoding="utf-8").replace(
            '"numeric_offset": 0', '"numeric_offset": 1'), encoding="utf-8")
        label, dp = names.apply_nomenclature("Mid-Delta", 14.5, "Custom")
        self.assertEqual(dp, 14.5)
        self.assertEqual(names.image_asset_filename(dp, "Custom", label), "zeta-low.webp")
        self.assertIs(config_manager._merge_defaults({})["show_dan_images"], False)
        self.assertIs(config_manager._merge_defaults({"show_dan_images": "yes"})["show_dan_images"], False)

    def test_default_badges_only_use_single_signs_for_every_rank(self):
        for level, code in names._IMAGE_CODES.items():
            ext = "svg" if level <= 10 else "webp"
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(level, "th")
            rank = str(level) + suffix if level <= 10 else code.title()
            for tier, part, fraction in (("Low", "-mid-low", 0.1),
                                          ("Mid", "", 0.5),
                                          ("High", "-mid-high", 0.9)):
                with self.subTest(level=level, tier=tier):
                    label = tier + "-" + rank
                    self.assertEqual(names.image_asset_filename(
                        level + fraction, "Default", label), f"{code}{part}.{ext}")
        self.assertEqual(names.image_asset_filename(11.0, "Default", "High-10th"),
                         "10-mid-high.svg")
        self.assertIsNone(names.image_asset_filename(14.43, "Default", "Unknown"))
        self.assertEqual(names.image_asset_filename(10.05, "Default"), "10-mid-low.svg")
        self.assertEqual(names.image_asset_filename(10.95, "Default"), "10-mid-high.svg")

    def test_five_tier_profiles_keep_all_five_signs(self):
        for index, part in enumerate(names._IMAGE_TIERS):
            for profile, value in (("--/++", 10.0 + 0.2 * index + 0.1),
                                   ("MMA", 9.5 + 0.2 * index + 0.1)):
                label, dp = names.apply_nomenclature("Mid-10th", value, profile)
                self.assertEqual(names.image_asset_filename(dp, profile, label),
                                 "10" + part + ".svg")

    def test_unclassified_custom_profile_uses_actual_default_label(self):
        names.ensure_builtin_files()
        custom = self.folder / "nomenclatures" / "Custom.json"
        template = names.load_profile("MMA")
        template["dans"].pop("14")
        import json
        custom.write_text(json.dumps(template), encoding="utf-8")
        label, dp = names.apply_nomenclature("High-Delta", 14.4, "Custom")
        self.assertEqual(label, "High-Delta")
        self.assertEqual(names.image_asset_filename(dp, "Custom", label),
                         "delta-mid-high.webp")

    def test_color_keys_for_both_formats(self):
        self.assertEqual(names.color_key_from_label("Low-Alpha"), "Alpha")
        self.assertEqual(names.color_key_from_label("Alpha low"), "Alpha")
        self.assertEqual(names.color_key_from_label("Emik Zeta high"), "Zeta")
        self.assertEqual(names.color_key_from_label("Thaumiel Eta mid"), "Eta")
        self.assertEqual(names.color_key_from_label("CloverWisp Theta mid"), "Theta")
        self.assertEqual(names.color_key_from_label("Alpha++"), "Alpha")
        self.assertEqual(names.color_key_from_label("Emik Zeta++"), "Zeta")
        self.assertEqual(names.color_key_from_label("Thaumiel Eta--"), "Eta")


if __name__ == "__main__":
    unittest.main()
