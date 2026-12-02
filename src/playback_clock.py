"""Pure Etterna song-clock helpers, shared by display and diagnostics."""
import math

MAX_SAMPLE_AGE = 0.40
GAMEPLAY_HOLDOVER = 1.20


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
    if (gameplay_active and gameplay_received > 0
            and 0 <= now - gameplay_received < GAMEPLAY_HOLDOVER):
        return "Gameplay", now - gameplay_received, gameplay_time, gameplay_rate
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

def read_gameplay_sample(path, previous_mtime):
    """Accept complete snapshots only; retry a partial write next poll.

    Return (mtime_ns, (music_ms, rate, playing)), or None. Never consume
    an mtime until all required fields have been parsed successfully.
    """
    try:
        before = path.stat()
        if before.st_mtime_ns == previous_mtime:
            return None
        text = path.read_text(encoding="utf-8")
        after = path.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            return None
        if not text.endswith("\n"):
            return None
        fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        music = float(fields["music_seconds"]) * 1000.0
        rate = float(fields["rate"])
        playing = fields["playing"]
        if not math.isfinite(music) or not math.isfinite(rate) or rate <= 0:
            return None
        if playing not in ("0", "1"):
            return None
    except (OSError, UnicodeError, ValueError, KeyError):
        return None
    return after.st_mtime_ns, (music, rate, playing == "1")


class GameplayCursorClock:
    """Slew small receipt-time errors without disturbing real song seeks.

    The source remains Etterna's audio clock. Wall time only extrapolates
    briefly; it cannot continue indefinitely if the bridge disappears.
    """
    def __init__(self):
        self.reset()
        self.max_tick_gap_ms = 0.0
        self.max_sample_gap_ms = 0.0
        self.max_sample_age_ms = 0.0

    def reset(self):
        self.key = None
        self.last_now = None
        self.last_received = None
        self.last_music = None
        self.position = None
        self.unchanged_since = None

    def update(self, sample, chart_rate, now, key):
        source, age, music, rate = sample
        target = aligned_cursor_ms(sample, chart_rate)
        if source != "Gameplay" or target is None:
            self.reset()
            return target

        received = now - age
        self.max_sample_age_ms = max(self.max_sample_age_ms, age * 1000.0)
        if self.key != key or self.last_now is None or now < self.last_now:
            self.reset()
            self.key, self.last_now = key, now
            self.last_received, self.last_music = received, music
            self.position = target
            return target

        dt = now - self.last_now
        self.max_tick_gap_ms = max(self.max_tick_gap_ms, dt * 1000.0)
        seek = False
        if received > self.last_received + 1e-6:
            gap = received - self.last_received
            self.max_sample_gap_ms = max(self.max_sample_gap_ms, gap * 1000.0)
            delta = (music - self.last_music) / chart_rate
            # A rewind or a forward discontinuity is not receipt jitter.
            seek = delta < -250.0 or delta > gap * 1000.0 + 500.0
            if abs(delta) < 0.01:
                if self.unchanged_since is None:
                    self.unchanged_since = self.last_received
            else:
                self.unchanged_since = None
            self.last_received, self.last_music = received, music

        self.last_now = now
        if seek:
            self.position = target
        elif (self.unchanged_since is not None
              and received - self.unchanged_since >= 0.25):
            # A repeatedly stationary song clock is not a moving song.
            # Hold the display until motion resumes; do not invent progress.
            pass
        else:
            predicted = self.position + dt * 1000.0
            error = target - predicted
            limit = dt * 250.0
            self.position = predicted + max(-limit, min(limit, error))
        return self.position

    def metrics(self):
        return {
            "max_tick_gap_ms": round(self.max_tick_gap_ms, 1),
            "max_sample_gap_ms": round(self.max_sample_gap_ms, 1),
            "max_sample_age_ms": round(self.max_sample_age_ms, 1),
        }
