import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import bridge_installer as bridges
import update_checker as updates
import config_manager
import debug_console
import update_dialog


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "Save").mkdir()
        self.theme = self.root / "Themes" / "Rebirth"
        self.bg = self.theme / "BGAnimations"
        self.bg.mkdir(parents=True)

    def screen(self, screen, raw='local t = Def.ActorFrame {}\nreturn t\n', direct=False, bg=None):
        bg = bg or self.bg
        target = bg / (screen + ".lua") if direct else bg / screen / "default.lua"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw.encode("utf-8"))
        return target

    def test_install_repair_is_idempotent_and_preserves_other_hooks(self):
        select = self.screen("ScreenSelectMusic decorations",
            'local t = Def.ActorFrame {}\r\nt[#t+1] = LoadActor("mma_bridge.lua")\r\nreturn t\r\n')
        self.screen("ScreenGameplay overlay", direct=True)
        original = select.read_bytes()
        self.assertEqual(len(bridges.plan(self.root, "Rebirth")), 5)
        self.assertEqual(select.read_bytes(), original)
        self.assertEqual(bridges.install(self.root, "Rebirth"), 5)
        self.assertEqual(select.with_name("default.lua.ethan-backup").read_bytes(), original)
        self.assertIn(b'mma_bridge.lua', select.read_bytes())
        self.assertIn(b'\r\n', select.read_bytes())
        self.assertEqual(bridges.install(self.root, "Rebirth"), 0)
        (select.parent / "daniel_bridge.lua").write_text("old")
        self.assertEqual(bridges.install(self.root, "Rebirth"), 1)
        self.assertEqual(bridges.plan(self.root, "Rebirth"), {})

    def test_line_endings_do_not_trigger_false_bridge_update(self):
        select = self.screen("ScreenSelectMusic decorations")
        self.screen("ScreenGameplay overlay")
        bridges.install(self.root, "Rebirth")
        for name in bridges.SCREENS["ScreenSelectMusic decorations"]:
            actor = select.parent / name
            data = actor.read_bytes().replace(b"\r\n", b"\n")
            actor.write_bytes(data.replace(b"\n", b"\r\n"))
        self.assertEqual(bridges.plan(self.root, "Rebirth"), {})
        actor = select.parent / "daniel_bridge.lua"
        actor.write_bytes(actor.read_bytes() + b"\n-- user change")
        changes = bridges.plan(self.root, "Rebirth")
        self.assertEqual(bridges.change_details(changes, self.root, "Rebirth"),
                         [("daniel_bridge.lua", "outdated")])

    def test_status_distinguishes_missing_actor_outdated_actor_and_hook(self):
        select = self.screen("ScreenSelectMusic decorations")
        self.screen("ScreenGameplay overlay")
        bridges.install(self.root, "Rebirth")
        (select.parent / "daniel_bridge.lua").unlink()
        (select.parent / "daniel_menu_bridge.lua").write_text("-- old")
        select.write_text('local t = Def.ActorFrame {}\nreturn t\n')
        changes = bridges.plan(self.root, "Rebirth")
        self.assertEqual(set(bridges.change_details(changes, self.root, "Rebirth")), {
            ("BGAnimations/ScreenSelectMusic decorations/default.lua", "hook"),
            ("daniel_bridge.lua", "missing"),
            ("daniel_menu_bridge.lua", "outdated"),
        })
        bridges.install(self.root, "Rebirth")
        self.assertEqual(bridges.plan(self.root, "Rebirth"), {})

    def test_inherited_screen_keeps_parent_untouched(self):
        self.screen("ScreenSelectMusic decorations")
        (self.theme / "metrics.ini").write_text("[Global]\nFallbackTheme=Parent\n")
        parent = self.screen("ScreenGameplay overlay", direct=True,
                             bg=self.root / "Themes" / "Parent" / "BGAnimations")
        original = parent.read_bytes()
        bridges.install(self.root, "Rebirth")
        wrapper = self.bg / "ScreenGameplay overlay" / "default.lua"
        self.assertIn(b'/Themes/Parent/BGAnimations/ScreenGameplay overlay.lua', wrapper.read_bytes())
        self.assertIn(b'daniel_gameplay_bridge.lua', wrapper.read_bytes())
        self.assertEqual(parent.read_bytes(), original)
        self.assertEqual(bridges.install(self.root, "Rebirth"), 0)

    def test_unknown_lua_does_not_modify_any_files(self):
        select = self.screen("ScreenSelectMusic decorations")
        self.screen("ScreenGameplay overlay", "return Def.ActorFrame {}\n")
        before = select.read_bytes()
        with self.assertRaises(ValueError):
            bridges.install(self.root, "Rebirth")
        self.assertEqual(select.read_bytes(), before)
        self.assertFalse((select.parent / "daniel_bridge.lua").exists())

    def test_preferences(self):
        (self.root / "Save" / "Preferences.ini").write_text("[Options]\nTheme=Other\n")
        (self.root / "Themes" / "Other").mkdir()
        self.assertEqual(bridges.preferred_theme(self.root, bridges.themes(self.root)), "Other")


class UpdateTests(unittest.TestCase):
    def test_release_api_uses_current_repository(self):
        with patch.object(updates, "urlopen", return_value=io.BytesIO(
                json.dumps({"tag_name": "v2.1.0"}).encode())) as request:
            self.assertEqual(updates.check_latest(),
                             ("v2.1.0", "https://github.com/JoseMGS3/Ethan/releases/tag/v2.1.0#assets"))
            self.assertEqual(request.call_args.args[0].full_url,
                             "https://api.github.com/repos/JoseMGS3/Ethan/releases/latest")

    def test_version_and_release_page(self):
        for tag, expected in [("v1.1.1", None), ("v2.0.0", None),
                              ("v2.10.0", "v2.10.0")]:
            with patch.object(updates, "urlopen", return_value=io.BytesIO(
                    json.dumps({"tag_name": tag}).encode())):
                result = updates.check_latest()
                if expected:
                    self.assertEqual(result, (tag,
                        "https://github.com/JoseMGS3/Ethan/releases/tag/" + tag + "#assets"))
                else:
                    self.assertIsNone(result)

    def test_no_download_without_user_approval(self):
        with patch.object(update_dialog, "os") as fake_os, \
             patch.object(update_dialog, "_native_dialog", return_value=False) as native:
            fake_os.name = "nt"
            self.assertFalse(update_dialog.ask_download(None, "Update", "New version", "Download", "Cancel"))
            native.assert_called_once()

    def test_console_stream_safe_after_detach(self):
        underlying = io.StringIO()
        console = debug_console._ConsoleStream(underlying)
        console.write("live")
        self.assertEqual(underlying.getvalue(), "live")
        console.close()
        self.assertEqual(console.write("late"), 4)
        console.flush()

    def test_updates_config(self):
        self.assertTrue(config_manager._merge_defaults({})["check_updates_on_startup"])
        self.assertFalse(config_manager._merge_defaults(
            {"check_updates_on_startup": False})["check_updates_on_startup"])
        self.assertTrue(config_manager._merge_defaults(
            {"check_updates_on_startup": "false"})["check_updates_on_startup"])


if __name__ == "__main__":
    unittest.main()
