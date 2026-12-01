"""2.0 note-normalization regression tests (no C++ engine required)."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import chart_loader as loader


class NormalizedChartTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def write(self, name, content):
        target = self.folder / name
        target.write_text(content, encoding="utf-8")
        return loader.load_chart_file(target)

    def sm(self, rows, timing=""):
        bpm = "" if "#BPMS:" in timing else "#BPMS:0=120;\n"
        return self.write(
            "sample.sm",
            "#TITLE:Example;\n" + bpm + timing
            + "\n#NOTES:dance-single::Hard:10:0,0,0,0,0:\n"
            + rows + "\n;\n",
        )

    def test_osu_preserves_legacy_pairs_and_exposes_hold_ends(self):
        data = self.write(
            "notes.osu",
            "osu file format v14\n"
            "CircleSize:4\n[HitObjects]\n"
            "64,192,1000,1,0,0:0:0:0:\n"
            "192,192,1500,128,0,2100:0:0:0:\n",
        )
        self.assertEqual(data["notes"], [(0, 1000), (1, 1500)])
        self.assertEqual(
            loader.normalize_chart_notes(data),
            [(0, 1000, -1), (1, 1500, 2100)],
        )

    def test_osu_decimal_four_keys_are_preserved_for_both_engines(self):
        # The old parser interpreted CircleSize:4.000000 as 10K.
        for circle_size in ("4", "4.0", "4.000000", " 4.0 // comment"):
            with self.subTest(circle_size=circle_size):
                data = self.write(
                    "decimal_4k.osu",
                    "osu file format v14\n"
                    "[General]\nMode:3\n"
                    "[Difficulty]\nCircleSize:" + circle_size + "\n"
                    "[HitObjects]\n"
                    "64,192,1000,1,0,0:0:0:0:\n"
                    "192,192,1500,128,0,2100:0:0:0:\n",
                )
                self.assertEqual(data["keycount"], 4)
                self.assertEqual(data["notes"], [(0, 1000), (1, 1500)])
                self.assertEqual(
                    loader.normalize_chart_notes(data),
                    [(0, 1000, -1), (1, 1500, 2100)],
                )

    def test_osu_metadata_without_source_does_not_swallow_difficulty(self):
        # Source is optional, and [Metadata] normally precedes
        # [Difficulty] in real osu!mania files.
        data = self.write(
            "missing_source.osu",
            "osu file format v14\n[General]\nMode:3\n"
            "[Metadata]\nTitle:Example\nArtist:Artist\n"
            "Creator:Mapper\nVersion:Hard\n"
            "[Difficulty]\nHPDrainRate:5\nCircleSize:4.0\n"
            "OverallDifficulty:8\n"
            "[HitObjects]\n"
            "64,192,1000,1,0,0:0:0:0:\n"
            "192,192,1500,128,0,2200:0:0:0:\n",
        )
        self.assertEqual(data["keycount"], 4)
        self.assertEqual(len(data["notes"]), 2)
        self.assertEqual(
            loader.normalize_chart_notes(data),
            [(0, 1000, -1), (1, 1500, 2200)],
        )

    def test_osu_ten_keys_and_decimal_six_keys_remain_rejected(self):
        for circlesize in ("6", "6.0", "10", "10.0", "4.5"):
            with self.subTest(circlesize=circlesize):
                data_content = (
                    "osu file format v14\n"
                    "[Difficulty]\nCircleSize:" + circlesize + "\n"
                    "[HitObjects]\n"
                    "64,192,1000,1,0,0:0:0:0:\n"
                )
                if circlesize == "4.5":
                    with self.assertRaisesRegex(ValueError, "CircleSize"):
                        self.write("noninteger.osu", data_content)
                    continue
                data = self.write("non4k.osu", data_content)
                self.assertNotEqual(data["keycount"], 4)
                with self.assertRaisesRegex(ValueError, "4K"):
                    loader.normalize_chart_notes(data)

    def test_osu_invalid_circlesize_is_reported(self):
        for circlesize in ("notanumber", "nan", "inf", "-4", "0"):
            with self.subTest(circlesize=circlesize):
                with self.assertRaisesRegex(ValueError, "CircleSize"):
                    self.write(
                        "broken_circlesize.osu",
                        "CircleSize:" + circlesize + "\n"
                        "[HitObjects]\n"
                        "64,192,1000,1,0,0:0:0:0:\n",
                    )

    def test_osu_rejects_non_four_key_charts(self):
        data = self.write(
            "six.osu",
            "CircleSize:6\n[HitObjects]\n64,192,1000,1,0,0:0:0:0:\n",
        )
        with self.assertRaisesRegex(ValueError, "4K"):
            loader.normalize_chart_notes(data)

    def test_sm_hold_spans_measures_and_legacy_output_is_preserved(self):
        data = self.sm(
            "2000\n0100\n000M\n0000,\n"
            "0000\n3000\n0000\n0000"
        )
        chart = data["charts"][0]
        self.assertEqual(
            loader.normalize_chart_notes(data, chart),
            [(0, 0, 2500), (1, 500, -1)],
        )
        old, ignored = loader.convert_stepmania_chart(data, chart)
        self.assertEqual(old, [(0, 0.0), (1, 500.0)])
        self.assertEqual(ignored["M"], 1)

    def test_sm_and_osu_match_fractional_millisecond_heads_and_ln_tails(self):
        # Minimal independent reconstruction of the user's converted
        # BPM-160 map: osu! stores integer milliseconds by truncation.
        sm = self.sm(
            "0000\n0000\n0000\n0000\n0000\n0200\n0000\n0000,"
            "\n1300\n0100\n0010\n0000\n0000\n0001\n0000\n0000",
            timing="#BPMS:0=160;\n#OFFSET:-0.400;\n",
        )
        osu = self.write(
            "equivalent.osu",
            "osu file format v14\n[Difficulty]\nCircleSize:4\n"
            "[HitObjects]\n"
            "192,192,1337,128,0,1900:0:0:0:0:\n"
            "64,192,1900,1,0,0:0:0:0:\n"
            "192,192,2087,1,0,0:0:0:0:\n"
            "320,192,2275,1,0,0:0:0:0:\n"
            "448,192,2837,1,0,0:0:0:0:\n",
        )
        sm_chart = sm["charts"][0]
        expected = [
            (1, 1337, 1900),
            (0, 1900, -1),
            (1, 2087, -1),
            (2, 2275, -1),
            (3, 2837, -1),
        ]
        self.assertEqual(loader.normalize_chart_notes(sm, sm_chart), expected)
        self.assertEqual(loader.normalize_chart_notes(osu), expected)
        # Legacy continues to consume fractional milliseconds, unchanged.
        old, ignored = loader.convert_stepmania_chart(sm, sm_chart)
        self.assertEqual(old[0], (1, 1337.5))
        self.assertEqual(ignored, {})

    def test_stepmania_floor_tolerance_keeps_exact_integral_milliseconds(self):
        # BPM 160, offset -0.400, beat 42 is mathematically 16150 ms.
        # Floating-point accumulation can produce 16149.999999999998.
        prefix = ",".join(["0000"] * 10)
        sm = self.sm(
            prefix + ",0000\n0000\n1100\n0000",
            timing="#BPMS:0=160;\n#OFFSET:-0.400;\n",
        )
        self.assertEqual(
            loader.normalize_chart_notes(sm, sm["charts"][0]),
            [(0, 16150, -1), (1, 16150, -1)],
        )

    def test_ssc_matches_osu_fractional_milliseconds_with_chart_timing(self):
        ssc = self.write(
            "equivalent.ssc",
            "#BPMS:0=120;\n#OFFSET:0;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n"
            "#DIFFICULTY:Challenge;\n#METER:14;\n"
            "#BPMS:0=160;\n#OFFSET:-0.400;\n"
            "#NOTES:0000\n0000\n0000\n0000\n0000\n0200\n0000\n0000,"
            "1300\n0100\n0010\n0000\n0000\n0001\n0000\n0000;\n",
        )
        self.assertEqual(
            loader.normalize_chart_notes(ssc, ssc["charts"][0]),
            [(1, 1337, 1900), (0, 1900, -1), (1, 2087, -1),
             (2, 2275, -1), (3, 2837, -1)],
        )

    def test_sm_roll_end_and_skipped_mines_lifts_fakes(self):
        data = self.sm("4000\n000L\n000F\n3000")
        self.assertEqual(
            loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, 0, 1500)],
        )

    def test_sm_uses_bpm_changes_stops_delays_and_offset(self):
        data = self.sm(
            "2000\n0100\n3000\n0000",
            timing=(
                "#BPMS:0=120,1=240;\n"
                "#STOPS:1=0.3;\n"
                "#DELAYS:1=0.2;\n"
                "#OFFSET:0.1;\n"
            ),
        )
        self.assertEqual(
            loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, -100, 1150), (1, 600, -1)],
        )

    def test_ssc_chart_specific_timing_and_empty_stop_override(self):
        data = self.write(
            "override.ssc",
            "#BPMS:0=120;\n#STOPS:1=2;\n#OFFSET:0;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n"
            "#DIFFICULTY:Hard;\n#METER:10;\n"
            "#BPMS:0=240;\n#STOPS:;\n#OFFSET:0.1;\n"
            "#NOTES:\n2000\n0000\n3000\n0000;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n"
            "#DIFFICULTY:Easy;\n#METER:4;\n"
            "#NOTES:\n1000\n0000\n0100\n0000;\n",
        )
        first, second = data["charts"]
        self.assertEqual(
            loader.normalize_chart_notes(data, first),
            [(0, -100, 400)],
        )
        self.assertEqual(
            loader.normalize_chart_notes(data, second),
            [(0, 0, -1), (1, 3000, -1)],
        )
        # Converting an SSC chart must never mix notes from other charts.
        self.assertEqual(len(loader.normalize_chart_notes(data, first)), 1)

    def test_chart_must_be_selected_for_stepmania(self):
        data = self.sm("1000\n0000\n0000\n0000")
        with self.assertRaisesRegex(ValueError, "Select"):
            loader.normalize_chart_notes(data)

    def test_warp_reference_sm_has_exact_compressed_timing(self):
        data = loader.load_chart_file(
            ROOT / "tests" / "fixtures" / "warp_reference.sm"
        )
        chart = data["charts"][0]
        expected = [
            (0, 0, -1), (1, 500, -1), (2, 1000, -1), (3, 1500, -1),
            (0, 2000, 3000), (1, 2500, -1), (3, 3000, -1),
            (2, 3500, -1),
        ]
        self.assertEqual(loader.normalize_chart_notes(data, chart), expected)
        legacy, ignored = loader.convert_stepmania_chart(data, chart)
        self.assertEqual(legacy, [(col, float(head)) for col, head, _ in expected])
        self.assertEqual(ignored, {})
        self.assertEqual(loader.rate_normalized_notes(expected, rate=1.25), [
            (0, 0, -1), (1, 400, -1), (2, 800, -1), (3, 1200, -1),
            (0, 1600, 2400), (1, 2000, -1), (3, 2400, -1),
            (2, 2800, -1),
        ])

    def test_explicit_warp_fixture_matches_compressed_reference(self):
        data = loader.load_chart_file(
            ROOT / "tests" / "fixtures" / "warp_explicit.ssc"
        )
        chart = data["charts"][0]
        self.assertEqual(chart["warps"], [(4.0, 4.0)])
        with self.assertRaisesRegex(NotImplementedError, "WARPS"):
            loader.convert_stepmania_chart(data, chart)
        reference = loader.load_chart_file(
            ROOT / "tests" / "fixtures" / "warp_reference.sm"
        )
        expected = loader.normalize_chart_notes(reference, reference["charts"][0])
        self.assertEqual(loader.normalize_chart_notes(data, chart), expected)
        self.assertEqual(len(expected), 8)

    def test_implicit_sm_warp_fixtures_match_compressed_reference(self):
        folder = ROOT / "tests" / "fixtures"
        reference = loader.load_chart_file(folder / "warp_reference.sm")
        expected = loader.normalize_chart_notes(reference, reference["charts"][0])
        for name in ("warp_negative_bpm.sm", "warp_negative_stop.sm",
                     "warp_fast_bpm.sm"):
            with self.subTest(name=name):
                data = loader.load_chart_file(folder / name)
                self.assertEqual(loader.normalize_chart_notes(
                    data, data["charts"][0]), expected)

    def test_sm_negative_bpm_recovery_uses_new_bpm(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        timing = convert_sm_timing(bpms=[(0, 120), (4, -120), (8, 240)],
                                   stops=[], delays=[], offset=0)
        self.assertEqual(timing["warps"], [(4, 12)])
        clock = SSCWarpTiming(**timing)
        self.assertFalse(clock.is_judgable(15))
        self.assertTrue(clock.is_judgable(16))
        self.assertEqual(clock.seconds(16), 2)
        self.assertEqual(clock.seconds(17), 2.25)

    def test_sm_positive_stop_repays_debt_and_leaves_surplus(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        timing = convert_sm_timing(bpms=[(0, 120)],
            stops=[(4, -2), (5, 2)], delays=[], offset=0)
        self.assertEqual(timing["warps"], [(4, 1)])
        self.assertEqual(timing["stops"], [(5, .5)])
        clock = SSCWarpTiming(**timing)
        self.assertFalse(clock.is_judgable(4))
        self.assertTrue(clock.is_judgable(5))
        self.assertEqual(clock.seconds(5), 2)
        self.assertEqual(clock.seconds(6), 3)

    def test_sm_positive_stop_inside_fast_warp_is_judgable(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        timing = convert_sm_timing(bpms=[(0, 120), (4, 10000000), (8, 120)],
            stops=[(6, .25)], delays=[], offset=0)
        clock = SSCWarpTiming(**timing)
        self.assertFalse(clock.is_judgable(4))
        self.assertTrue(clock.is_judgable(6))
        self.assertEqual(clock.seconds(6), 2)
        self.assertFalse(clock.is_judgable(7))
        self.assertEqual(clock.seconds(8), 2.25)

    def test_sm_pre_zero_stop_adjusts_offset(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        timing = convert_sm_timing(bpms=[(0, 120)], stops=[(-1, -.25)],
                                   delays=[], offset=0)
        self.assertEqual(timing["offset"], .25)
        self.assertEqual(SSCWarpTiming(**timing).seconds(0), -.25)

    def test_sm_terminal_warp_filters_remaining_rows(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        for bpm in (-120, 10000000):
            with self.subTest(bpm=bpm):
                timing = convert_sm_timing(bpms=[(0, 120), (4, bpm)],
                                           stops=[], delays=[], offset=0)
                clock = SSCWarpTiming(**timing)
                self.assertTrue(clock.is_judgable(3))
                self.assertFalse(clock.is_judgable(4))
                self.assertFalse(clock.is_judgable(1000))
                self.assertEqual(clock.seconds(1000), 2)

    def test_sm_freezes_and_row_notation_only_change_xdc1(self):
        data = self.sm("1000\n0100\n0010\n0001,\n1000\n0100\n0010\n0001",
                       timing="#FREEZES:96r=-1;\n")
        self.assertEqual(data["stops"], [])
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, 0, -1), (1, 500, -1), (0, 1000, -1), (1, 1500, -1),
             (2, 2000, -1), (3, 2500, -1)])
        old, _ = loader.convert_stepmania_chart(data, data["charts"][0])
        self.assertEqual(len(old), 8)

    def test_sm_initial_warp_and_zero_bpm(self):
        from stepmania_timing import SSCWarpTiming, convert_sm_timing
        clock = SSCWarpTiming(**convert_sm_timing(
            bpms=[(0, -120), (2, 0), (4, 120)], stops=[], delays=[], offset=0))
        self.assertFalse(clock.is_judgable(0))
        self.assertFalse(clock.is_judgable(7))
        self.assertTrue(clock.is_judgable(8))
        self.assertEqual(clock.seconds(8), 0)

    def test_sm_warps_are_rejected_without_approximation(self):
        data = self.sm("1000\n0000\n0000\n0000",
                       timing="#WARPS:1=2;\n")
        with self.assertRaisesRegex(NotImplementedError, "WARPS"):
            loader.normalize_chart_notes(data, data["charts"][0])

    def test_ssc_warps_use_chart_override(self):
        data = self.write(
            "warps.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:1=2;\n#NOTEDATA:;\n"
            "#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#BPMS:0=120;\n#WARPS:;\n"
            "#NOTES:\n1000\n0100\n0010\n0001;\n",
        )
        self.assertEqual(
            loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, 0, -1), (1, 500, -1), (2, 1000, -1), (3, 1500, -1)],
        )

    def test_warp_clock_stops_delays_and_bpm_inside_warp(self):
        from stepmania_timing import SSCWarpTiming
        clock = SSCWarpTiming(bpms=[(0, 120), (6, 240)],
                              stops=[(5, .25)], delays=[(6, .5)],
                              warps=[(4, 4)], offset=.1)
        for beat, seconds, judgable in [
            (3, 1.4, True), (4, 1.9, False), (5, 1.9, True),
            (6, 2.65, True), (7, 2.65, False), (8, 2.65, True),
            (9, 2.9, True),
        ]:
            with self.subTest(beat=beat):
                self.assertAlmostEqual(clock.seconds(beat), seconds)
                self.assertEqual(clock.is_judgable(beat), judgable)

    def test_nested_warps_match_native_separate_time_and_judgment(self):
        from stepmania_timing import SSCWarpTiming
        clock = SSCWarpTiming(bpms=[(0, 120)], stops=[], delays=[],
                              warps=[(4, 8), (6, 2)], offset=0)
        self.assertFalse(clock.is_judgable(4))
        self.assertFalse(clock.is_judgable(7))
        self.assertTrue(clock.is_judgable(8))
        self.assertEqual(clock.seconds(8), 2)
        self.assertEqual(clock.seconds(12), 2)
        self.assertEqual(clock.seconds(13), 2.5)

    def test_adjacent_warps_fractional_rows_and_old_ssc(self):
        from stepmania_timing import SSCWarpTiming
        clock = SSCWarpTiming(bpms=[(0, 120)], stops=[], delays=[],
                              warps=[(1.333333, 1.0), (2.333333, .5)], offset=0)
        self.assertFalse(clock.is_judgable(4 / 3))
        self.assertFalse(clock.is_judgable(7 / 3))
        self.assertTrue(clock.is_judgable(17 / 6))
        self.assertAlmostEqual(clock.seconds(17 / 6), 2 / 3)
        old = SSCWarpTiming(bpms=[(0, 120)], stops=[], delays=[],
                            warps=[(4, 8)], offset=0, version=.6)
        self.assertFalse(old.is_judgable(7))
        self.assertTrue(old.is_judgable(8))
        self.assertEqual(old.seconds(9), 2.5)

    def test_ssc_local_warp_uses_whole_local_timing(self):
        data = self.write("split_warp.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#STOPS:3=1;\n"
            "#WARPS:0=2;\n#NOTEDATA:;\n#STEPSTYPE:dance-single;\n"
            "#DIFFICULTY:Hard;\n#METER:10;\n#BPMS:0=240;\n#WARPS:1=1;\n"
            "#NOTES:\n1000\n0100\n0010\n0001;\n")
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
                         [(0, 0, -1), (2, 250, -1), (3, 500, -1)])

    def test_ssc_empty_local_timing_inherits_global_warp(self):
        data = self.write("empty_local.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:1=2;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#WARPS:;\n#NOTES:\n1000\n0100\n0010\n0001;\n")
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
                         [(0, 0, -1), (3, 500, -1)])

    def test_warp_clock_rejects_nonfinite_or_negative_timing(self):
        from stepmania_timing import SSCWarpTiming
        for warps in ([(4, float("nan"))], [(4, -2)], [(-1, 2)]):
            with self.subTest(warps=warps), self.assertRaises(ValueError):
                SSCWarpTiming(bpms=[(0, 120)], stops=[], delays=[],
                              warps=warps, offset=0)

    def test_warp_filters_fake_rows_and_hold_heads(self):
        data = self.write("warp_holds.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:2=4;\n#FAKES:7=1;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#NOTES:\n2000\n0100\n0020\n0000,\n"
            "0000\n0000\n3030\n0100;\n")
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
                         [(0, 0, 1000), (1, 500, -1)])

    def test_sm_ignores_orphan_tail_without_losing_valid_notes_or_lns(self):
        import warnings

        data = self.sm(
            "0030\n1000\n0000\n0000,\n"
            "0020\n0100\n0030\n0001,\n"
            "0030\n0000\n0000\n0000",
        )
        chart = data["charts"][0]
        # The strict low-level decoder still rejects malformed data.
        with self.assertRaisesRegex(ValueError, "Orphan hold tail"):
            loader._stepmania_hold_events(chart["note_data"])

        with warnings.catch_warnings(record=True) as observed:
            warnings.simplefilter("always")
            actual = loader.normalize_chart_notes(data, chart)
        self.assertEqual(actual, [
            (0, 500, -1),
            (2, 2000, 3000),
            (1, 2500, -1),
            (3, 3500, -1),
        ])
        self.assertEqual(len(observed), 1)
        self.assertIn("ignored 2 unmatched", str(observed[0].message))
        self.assertIn("column 2", str(observed[0].message))
        self.assertEqual(
            loader.rate_normalized_notes(actual, include_long_notes=False),
            [(0, 500, -1), (2, 2000, -1), (1, 2500, -1),
             (3, 3500, -1)],
        )
        # Legacy has always ignored LN tails, so it remains unchanged.
        old, ignored = loader.convert_stepmania_chart(data, chart)
        self.assertEqual(
            [(col, int(t)) for col, t in old],
            [(0, 500), (2, 2000), (1, 2500), (3, 3500)],
        )
        self.assertEqual(ignored, {})

    def test_ssc_ignores_only_orphan_tail_and_keeps_per_chart_timing(self):
        import warnings

        data = self.write(
            "orphan.ssc",
            "#BPMS:0=120;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n"
            "#DIFFICULTY:Hard;\n#METER:11;\n"
            "#BPMS:0=240;\n#NOTES:\n"
            "0030\n1000\n0020\n0030;\n",
        )
        with warnings.catch_warnings(record=True) as observed:
            warnings.simplefilter("always")
            actual = loader.normalize_chart_notes(data, data["charts"][0])
        self.assertEqual(actual, [
            (0, 250, -1), (2, 500, 750),
        ])
        self.assertEqual(len(observed), 1)
        self.assertIn("ignored 1 unmatched", str(observed[0].message))

    def test_malformed_holds_are_reported(self):
        cases = {
            # Orphan tails are now harmless, warned-about non-note events.
            # Other structural problems remain strict validation errors.
            "unclosed hold": "2000\n0000\n0000\n0000",
            "overlapping holds": "2000\n2000\n3000\n0000",
            "tap on hold": "2000\n1000\n3000\n0000",
            "non-four-key": "10000\n00000\n00000\n00000",
            "unsupported symbol": "A000\n0000\n0000\n0000",
        }
        for name, rows in cases.items():
            with self.subTest(case=name):
                data = self.sm(rows)
                with self.assertRaises(ValueError):
                    loader.normalize_chart_notes(data, data["charts"][0])

    def test_rate_scaling_preserves_tails_and_can_disable_ln(self):
        notes = [(0, -100, 1150), (1, 600, -1)]
        self.assertEqual(
            loader.rate_normalized_notes(notes, rate=1.5),
            [(0, -67, 766), (1, 400, -1)],
        )
        self.assertEqual(
            loader.rate_normalized_notes(notes, rate=1.5,
                                         include_long_notes=False),
            [(0, -67, -1), (1, 400, -1)],
        )
        self.assertEqual(
            loader.rate_normalized_notes([(0, 100, 400)], rate=0.75),
            [(0, 133, 533)],
        )

    def test_hold_end_must_not_be_confused_with_tap_sentinel(self):
        data = self.sm(
            "2000\n0000\n3000\n0000",
            timing="#OFFSET:1.001;\n",
        )
        with self.assertRaisesRegex(ValueError, "reserved tap marker"):
            loader.normalize_chart_notes(data, data["charts"][0])

        with self.assertRaisesRegex(ValueError, "after rate scaling"):
            loader.rate_normalized_notes(
                [(0, -3, -2)], rate=2.0
            )

    def test_warp_hold_and_roll_crossing_and_end_inside(self):
        data = self.write("crossing.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:4=4;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#NOTES:\n2000\n0400\n0020\n0001,\n"
            "0002\n0030\n0003\n0000,\n"
            "3000\n0300\n0010\n0001;\n")
        expected = [(0, 0, 2000), (1, 500, 2500), (2, 1000, 2000),
                    (3, 1500, -1), (2, 3000, -1), (3, 3500, -1)]
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]), expected)
        self.assertEqual(loader.rate_normalized_notes(expected, rate=1.25),
            [(0, 0, 1600), (1, 400, 2000), (2, 800, 1600),
             (3, 1200, -1), (2, 2400, -1), (3, 2800, -1)])

    def test_warp_hold_head_inside_is_discarded_even_if_tail_is_playable(self):
        data = self.write("head_inside.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:4=4;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#NOTES:\n1000\n0100\n0010\n0001,\n"
            "2000\n0400\n0000\n0000,\n"
            "3300\n0001\n0010\n0100;\n")
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, 0, -1), (1, 500, -1), (2, 1000, -1), (3, 1500, -1),
             (3, 2500, -1), (2, 3000, -1), (1, 3500, -1)])

    def test_warp_zero_duration_hold_becomes_tap_and_stop_survives(self):
        data = self.write("zero.ssc",
            "#VERSION:0.83;\n#BPMS:0=120;\n#WARPS:4=4;\n"
            "#STOPS:4=.25;\n#DELAYS:6=.25;\n"
            "#NOTEDATA:;\n#STEPSTYPE:dance-single;\n#DIFFICULTY:Hard;\n"
            "#METER:10;\n#NOTES:\n1000\n0100\n0010\n0001,\n"
            "2000\n3000\n0400\n0300,\n"
            "0010\n0001\n0100\n1000;\n")
        self.assertEqual(loader.normalize_chart_notes(data, data["charts"][0]),
            [(0, 0, -1), (1, 500, -1), (2, 1000, -1), (3, 1500, -1),
             (0, 2000, 2250), (1, 2500, -1), (2, 2500, -1),
             (3, 3000, -1), (1, 3500, -1), (0, 4000, -1)])

    def test_runtime_marker_preserves_real_negative_one_tail(self):
        data = self.sm("2000\n0000\n3000\n0100", timing="#OFFSET:1.001;\n")
        notes = loader.normalize_chart_notes(data, data["charts"][0], tap_marker=None)
        self.assertEqual(notes, [(0, -1001, -1), (1, 499, None)])
        self.assertEqual(loader.rate_normalized_notes(notes, rate=1, tap_marker=None),
                         notes)
        self.assertEqual(loader.rate_normalized_notes(
            [(0, -3, -2)], rate=2, tap_marker=None), [(0, -2, -1)])
        self.assertEqual(loader.rate_normalized_notes(
            [(0, 0, 1)], rate=2, tap_marker=None), [(0, 0, None)])

    def test_invalid_rates_rejected(self):
        for rate in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(rate=rate):
                with self.assertRaises(ValueError):
                    loader.rate_normalized_notes([], rate=rate)


if __name__ == "__main__":
    unittest.main()
