"""Keep retired TOSU code out of the Etterna runtime."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RuntimeCleanupTests(unittest.TestCase):
    def test_removed_websocket_and_superseded_readers(self):
        source = (ROOT / "src" / "daniel_etterna.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        retired = ["TOSU_WS","BREAK_ZERO_THRESHOLD_MS","TIME_JUMP_THRESHOLD_MS","_OSU_TIMEOUT","gameplay_prev_music_ms","gameplay_is_moving","current_song_time_ms","current_mod","_ws_receive_time","_ws_song_time_ms","_prev_song_time_ms","_prev_receive_time","_last_message_time","_paused","_pause_time_ms","_frozen_interp_ms","on_open","on_message","on_close","on_error","read_mods","get_rate_mod","_ws_loop","_message_timeout_watcher","_read_bridge_file","read_etterna_bridge","read_gameplay_bridge","read_menu_bridge","find_sm_file","normalize_difficulty","resolve_song_directory","set_dan_text"]
        defined = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertFalse(set(retired) & (defined | used))
        self.assertTrue({"etterna_bridge_loop", "etterna_menu_loop",
                         "etterna_gameplay_loop", "_update_etterna_cursor",
                         "resolve_step_file", "find_selected_sm_chart",
                         "_calculate_chart_difficulty"} <= defined)
