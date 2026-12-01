"""Cross-platform regression coverage for Linux paths and UI preferences."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import etterna_paths
import config_manager
import bridge_installer
import platform_ui


class LinuxPathsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.game = self.root / "game"
        self.game.mkdir()

    def test_portable_paths_and_absolute_song_paths(self):
        song = self.game / "Songs" / "Pack" / "Song"
        song.mkdir(parents=True)
        chart = song / "chart.sm"
        chart.touch()
        self.assertEqual(etterna_paths.resolve(self.game, "/Songs/Pack/Song/chart.sm"), chart)
        self.assertEqual(etterna_paths.resolve(self.game, str(chart)), chart)
        self.assertEqual(etterna_paths.resolve(self.game, r"Songs\Pack\Song\chart.sm"), chart)
        self.assertIsNone(etterna_paths.resolve(self.game, "../escape"))

    @unittest.skipIf(os.name == "nt", "Linux directory overrides")
    def test_separate_folders_and_case_resolution(self):
        save = self.root / "user" / "Save"
        themes = self.root / "user" / "Themes"
        songs = self.root / "music"
        save.mkdir(parents=True)
        chart = songs / "Pack" / "Song" / "chart.sm"
        chart.parent.mkdir(parents=True)
        chart.touch()
        with patch.dict(os.environ, {
            "ETHAN_ETTERNA_SAVE_DIR": str(save),
            "ETHAN_ETTERNA_THEMES_DIR": str(themes),
            "ETHAN_ETTERNA_SONGS_DIR": str(songs),
        }):
            self.assertTrue(config_manager.validate_etterna_root(self.game)[0])
            self.assertEqual(etterna_paths.resolve(self.game, "/songs/pack/song/chart.sm"), chart)
            for screen in bridge_installer.SCREENS:
                target = themes / "Parent" / "BGAnimations" / screen / "default.lua"
                target.parent.mkdir(parents=True)
                target.write_text("local t = Def.ActorFrame {}\nreturn t\n")
            child = themes / "Child"
            child.mkdir()
            (child / "metrics.ini").write_text("[Global]\nFallbackTheme=Parent\n")
            (save / "Preferences.ini").write_text("[Options]\nTheme=Child\n")
            self.assertEqual(bridge_installer.preferred_theme(self.game,
                             bridge_installer.themes(self.game)), "Child")
            bridge_installer.install(self.game, "Child")
            wrapper = child / "BGAnimations" / "ScreenGameplay overlay" / "default.lua"
            self.assertIn('/Themes/Parent/BGAnimations/', wrapper.read_text())
            self.assertFalse(bridge_installer.plan(self.game, "Child"))
            self.assertFalse(list((themes / "Parent").rglob("daniel*.lua")))

    def test_font_override_validation(self):
        for value in ("bad", "-1", "nan", "inf", "0"):
            with patch.dict(os.environ, {"DANIEL_FONT_SCALE": value}):
                self.assertEqual(platform_ui.scale_override(1.0), 1.0)
        with patch.dict(os.environ, {"DANIEL_FONT_SCALE": "1.25"}):
            self.assertEqual(platform_ui.scale_override(1.0), 1.25)


if __name__ == "__main__":
    unittest.main()
