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

def file_stamp(path):
    """Snapshot an existing file without deleting Etterna's state."""
    try:
        return path.stat().st_mtime_ns if path is not None else None
    except OSError:
        return None


def startup_selection_is_live(path, initial_stamp, menu_received, gameplay_received,
                              gameplay_active):
    """Accept cached selection only after new selection or live clock evidence."""
    stamp = file_stamp(path)
    return (stamp is not None and (stamp != initial_stamp or menu_received > 0
            or (gameplay_active and gameplay_received > 0)))


def read_bridge_snapshot(path, previous_mtime, required):
    """Read a stable, complete key=value snapshot, without consuming bad writes."""
    if path is None:
        return None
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
        fields = {}
        for line in text.splitlines():
            if "=" not in line:
                return None
            key, value = line.split("=", 1)
            if key in fields:
                return None
            fields[key] = value
        if not set(required).issubset(fields):
            return None
    except (OSError, UnicodeError):
        return None
    return after.st_mtime_ns, fields


def _finite_field(fields, name, scale=1.0):
    value = float(fields[name]) * scale
    if not math.isfinite(value):
        raise ValueError("Nonfinite bridge field")
    return value


def read_gameplay_sample(path, previous_mtime):
    result = read_bridge_snapshot(path, previous_mtime,
                                  ("music_seconds", "rate", "playing"))
    if result is None:
        return None
    stamp, fields = result
    try:
        music = _finite_field(fields, "music_seconds", 1000.0)
        rate = _finite_field(fields, "rate")
        playing = fields["playing"]
        if rate <= 0 or playing not in ("0", "1"):
            return None
    except (ValueError, KeyError):
        return None
    return stamp, (music, rate, playing == "1")


def read_menu_sample(path, previous_mtime):
    result = read_bridge_snapshot(path, previous_mtime,
                                  ("music_seconds", "sample_start", "rate"))
    if result is None:
        return None
    stamp, fields = result
    try:
        music = _finite_field(fields, "music_seconds", 1000.0)
        start = _finite_field(fields, "sample_start", 1000.0)
        rate = _finite_field(fields, "rate")
        if rate <= 0:
            return None
    except (ValueError, KeyError):
        return None
    return stamp, (music, start, rate)


def read_selection_sample(path):
    result = read_bridge_snapshot(path, None,
                                  ("step_file", "difficulty", "meter", "rate"))
    if result is None:
        return None
    _, fields = result
    # The bundled v4 actor always emits these fields, ending in msd_technical.
    # Older actors retain their existing reduced metadata compatibility.
    if fields.get("bridge_version") == "4":
        required = ("description", "stepstype", "msd_overall", "msd_stream",
                    "msd_jumpstream", "msd_handstream", "msd_stamina",
                    "msd_jackspeed", "msd_chordjack", "msd_technical")
        if not all(name in fields for name in required):
            return None
    try:
        if _finite_field(fields, "rate") <= 0:
            return None
    except (ValueError, KeyError):
        return None
    return fields


def clock_reference_time(now, snapshot):
    """A sample captured after the UI tick began is not from the future."""
    return max(now, snapshot.get("menu_received", 0.0),
               snapshot.get("gameplay_received", 0.0))


class GameplayCursorClock:
    """Slew small receipt-time errors without disturbing real song seeks.

    The source remains Etterna's audio clock. Wall time only extrapolates
    briefly; it cannot continue indefinitely if the bridge disappears.
    """
    def __init__(self):
        self.reset()
        self.metrics_key = None
        self.clear_metrics()

    def clear_metrics(self):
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
        self.paused = False

    def update(self, sample, chart_rate, now, key):
        if self.metrics_key != key:
            self.metrics_key = key
            self.clear_metrics()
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
        stationary = (self.unchanged_since is not None
                      and received - self.unchanged_since >= 0.25)
        if seek:
            self.paused = False
            self.position = target
        elif stationary:
            # Anchor to the actual stationary audio position, not an
            # extrapolated position ahead of the paused song.
            self.paused = True
            self.position = music / chart_rate
        elif self.paused:
            self.paused = False
            self.position = target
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
