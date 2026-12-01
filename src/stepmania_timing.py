"""XDC1 timing for explicit SSC warps (48 note rows per beat).

Reference: Etterna TimingData::FindEvent, GetElapsedTimeInternal and
IsWarpAtRow. Keep elapsed-time warping distinct from row judgeability.
"""
from bisect import bisect_right
import math

ROWS_PER_BEAT = 48


def note_row(beat):
    value = float(beat) * ROWS_PER_BEAT
    if not math.isfinite(value):
        raise ValueError("Nonfinite SSC timing row")
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def _row_values(pairs, name, *, positive=False):
    values = {}
    for beat, value in pairs:
        if not math.isfinite(beat) or not math.isfinite(value):
            raise ValueError(f"Nonfinite SSC {name} segment")
        if beat < 0 or (value <= 0 if positive else value < 0):
            raise ValueError(f"Unsupported SSC {name} segment: {beat}={value}")
        row = note_row(beat)
        if value == 0:
            values.pop(row, None)
        else:
            values[row] = value
    return values


def _ranges(pairs, name, version=0.83):
    ends = {}
    for beat, length in pairs:
        if not math.isfinite(beat) or not math.isfinite(length):
            raise ValueError(f"Nonfinite SSC {name} segment")
        if name == "WARPS" and version < 0.7 and length > beat:
            length -= beat
        if beat < 0 or length <= 0:
            raise ValueError(f"Unsupported SSC {name} segment: {beat}={length}")
        start = note_row(beat)
        length_rows = note_row(length)
        if length_rows <= 0:
            ends.pop(start, None)
        else:
            ends[start] = start + length_rows
    return ends


class SSCWarpTiming:
    """Precompute timing-event rows; queries cost O(log number of events)."""

    def __init__(self, *, bpms, stops, delays, warps, offset, version=0.83,
                 fakes=()):
        if not math.isfinite(offset) or not math.isfinite(version):
            raise ValueError("Nonfinite SSC offset or version")
        bpms = _row_values(bpms, "BPMS", positive=True)
        self.stops = _row_values(stops, "STOPS")
        self.delays = _row_values(delays, "DELAYS")
        self.warps = _ranges(warps, "WARPS", version)
        self.fakes = _ranges(fakes, "FAKES")
        self.warp_starts = sorted(self.warps)
        self.fake_starts = sorted(self.fakes)
        if not bpms:
            bpms = {0: 60.0}
        first = min(bpms)
        if first != 0:
            bpms[0] = bpms.pop(first)

        # Nested warps extend (never shorten) the active elapsed-time warp.
        self.rows = sorted({0, *bpms, *self.stops, *self.delays,
                            *self.warps, *self.warps.values()})
        self.markers = []
        self.after = []
        self.slopes = []
        current = -offset
        prev = 0
        bpm = bpms[0]
        destination = 0
        for row in self.rows:
            current += (row - max(prev, min(row, destination))) * 60.0 / (ROWS_PER_BEAT * bpm)
            bpm = bpms.get(row, bpm)
            current += self.delays.get(row, 0.0)
            self.markers.append(current)
            current += self.stops.get(row, 0.0)
            destination = max(destination, self.warps.get(row, 0))
            self.after.append(current)
            self.slopes.append(0.0 if row < destination else 60.0 / (ROWS_PER_BEAT * bpm))
            prev = row

    def seconds(self, beat):
        row = note_row(beat)
        index = bisect_right(self.rows, row) - 1
        if index < 0:
            raise ValueError("Negative SSC note row")
        if row == self.rows[index]:
            return self.markers[index]
        return self.after[index] + (row - self.rows[index]) * self.slopes[index]

    @staticmethod
    def _in_segment(row, starts, ends):
        index = bisect_right(starts, row) - 1
        return index >= 0 and row < ends[starts[index]]

    def is_judgable(self, beat):
        row = note_row(beat)
        if self._in_segment(row, self.fake_starts, self.fakes):
            return False
        if self._in_segment(row, self.warp_starts, self.warps):
            return row in self.stops or row in self.delays
        return True
