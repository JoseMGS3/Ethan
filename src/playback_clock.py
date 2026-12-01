"""Pure Etterna song-clock helpers, shared by display and diagnostics."""
import math

MAX_SAMPLE_AGE = 0.40


def chart_position_ms(music_ms, rate, elapsed_seconds=0.0):
    """Original audio position / rate, plus elapsed wall-clock time."""
    values = (music_ms, rate, elapsed_seconds)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(v) for v in values):
        raise ValueError("Non-finite Etterna playback data")
    if rate <= 0:
        raise ValueError("Etterna playback rate must be positive")
    return music_ms / rate + max(0.0, elapsed_seconds) * 1000.0


def select_bridge_clock(*, now, menu_time=0.0, menu_rate=1.0,
                        menu_received=0.0, gameplay_time=0.0,
                        gameplay_rate=1.0, gameplay_received=0.0,
                        gameplay_active=False):
    """Prefer a fresh gameplay clock, otherwise a fresh preview clock."""
    def fresh(received):
        return received > 0 and 0 <= now - received < MAX_SAMPLE_AGE

    if gameplay_active and fresh(gameplay_received):
        return "Gameplay", now - gameplay_received, gameplay_time, gameplay_rate
    if fresh(menu_received) and (
            not gameplay_active or menu_received > gameplay_received):
        return "Menu/Preview", now - menu_received, menu_time, menu_rate
    return "No fresh sample", None, None, None


def rates_match(chart_rate, bridge_rate):
    return (bridge_rate is not None and chart_rate > 0 and bridge_rate > 0
            and math.isclose(chart_rate, bridge_rate, rel_tol=1e-6, abs_tol=1e-6))


def aligned_cursor_ms(sample, chart_rate):
    """Never advance a graph using a sample belonging to another rate."""
    _, age, music, rate = sample
    if not rates_match(chart_rate, rate):
        return None
    try:
        return chart_position_ms(music, chart_rate, age)
    except ValueError:
        return None
