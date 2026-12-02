"""Python subprocess adapter for the upstream XDC1 4K engine.

This module is deliberately independent of DanielEtterna's current
Sunny calculator and GUI. Input notes are normalized (column, head_ms,
tail_ms), with tail=-1 for taps. The underlying XDC1 program reads one
space-separated row per note on stdin and emits JSON with --graph.

XDC1 by TheBagelOfMan (MIT): see xdc1/LICENSE.
"""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import dan_scale


def resolve_xdc1_binary(executable=None):
    """Find the native XDC1 executable in source and PyInstaller layouts."""
    explicit = executable if executable is not None else os.environ.get("XDC1_BIN_PATH")
    if explicit:
        target = Path(explicit).expanduser()
        if not target.is_file():
            raise FileNotFoundError(f"XDC1 executable not found: {target}")
        return target

    binary_name = "xdc1.exe" if os.name == "nt" else "xdc1"
    source_root = Path(__file__).resolve().parent
    directories = []
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        directories.extend((Path(bundled), Path(bundled) / "src"))
    directories.extend((source_root, source_root.parent / "build"))
    for folder in directories:
        target = folder / binary_name
        if target.is_file():
            return target
    raise FileNotFoundError(
        "XDC1 is not compiled. Build xdc1/xdc1.cpp to src/"
        + binary_name
        + " or set XDC1_BIN_PATH to a compatible native executable."
    )


# Match the native XDC1 analyse() duplicate policy, after rate scaling.
DUP_MS = 10
ENGINE_GRID_MS = 25
ENGINE_GRID_PADDING_MS = 1000
DEFAULT_ENGINE_GRID_POINTS = 1_000_000
MAX_CONFIGURABLE_GRID_POINTS = 4_000_000
MAX_ENGINE_NOTES = 1_000_000


def engine_grid_budget():
    """Bound grid allocations; support long marathon charts by default."""
    raw = os.environ.get("ETHAN_XDC1_MAX_GRID_POINTS", "")
    if not raw:
        return DEFAULT_ENGINE_GRID_POINTS
    if (len(raw) > 7 or not raw.isascii() or not raw.isdigit()
            or not 41 <= int(raw) <= MAX_CONFIGURABLE_GRID_POINTS):
        raise ValueError("ETHAN_XDC1_MAX_GRID_POINTS must be an integer from 41 to 4000000")
    return int(raw)


def canonicalize_notes(notes, *, tap_marker=-1):
    """Keep one press per column within the native 10-ms duplicate window.

    Preserve chords, the earliest head and the latest genuine hold tail.
    Work before shifting timestamps so negative song times are preserved.
    """
    normalized = []
    for entry in notes:
        if len(normalized) >= MAX_ENGINE_NOTES:
            raise ValueError("XDC1 chart exceeds the note limit")
        if len(entry) != 3:
            raise ValueError("Every note must have (column, head_ms, tail_ms)")
        col, head, tail = entry
        if (type(col) is not int or type(head) is not int
                or (tail != tap_marker and type(tail) is not int)):
            raise ValueError("XDC1 requires integer columns and milliseconds")
        if col not in (0, 1, 2, 3):
            raise ValueError(f"XDC1 supports only four columns, got {col}")
        if tail != tap_marker and tail < head:
            raise ValueError("Long-note end precedes its head")
        normalized.append((col, head, tail))
    merged = []
    last = {}
    for col, head, tail in sorted(normalized, key=lambda n: (n[1], n[0])):
        index = last.get(col)
        if index is not None and head - merged[index][1] <= DUP_MS:
            old_col, old_head, old_tail = merged[index]
            if tail != tap_marker and (old_tail == tap_marker or tail > old_tail):
                merged[index] = (old_col, old_head, tail)
            continue
        last[col] = len(merged)
        merged.append((col, head, tail))
    return merged


def _prepare_input(notes, *, tap_marker=-1):
    """Validate, canonicalize and shift negative heads for the C++ engine."""
    normalized = canonicalize_notes(notes, tap_marker=tap_marker)
    if len(normalized) < 2:
        raise ValueError("At least two distinct playable notes are required for XDC1")
    offset = max(0, -normalized[0][1])
    end = max(head if tail == tap_marker else max(head, tail)
              for _, head, tail in normalized) + offset
    points = (end + ENGINE_GRID_PADDING_MS) // ENGINE_GRID_MS + 1
    if points > engine_grid_budget():
        raise ValueError("XDC1 chart exceeds the grid point budget")
    rows = [
        f"{col} {head + offset} {tail + offset if tail != tap_marker else -1}"
        for col, head, tail in normalized
    ]
    return "\n".join(rows) + "\n", offset


def _read_nonnegative_number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Invalid XDC1 {field}: expected number")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"Invalid XDC1 {field}: nonfinite or negative")
    return number


def _run_cancellable(command, payload, timeout, flags, cancel_event):
    if cancel_event.is_set():
        raise RuntimeError("XDC1 calculation cancelled")
    deadline = time.monotonic() + timeout
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, creationflags=flags) as process:
        pending = payload
        try:
            while True:
                if cancel_event.is_set():
                    raise RuntimeError("XDC1 calculation cancelled")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    stdout, stderr = process.communicate(input=pending,
                                                          timeout=min(0.1, remaining))
                    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                except subprocess.TimeoutExpired:
                    pending = None  # communicate retains the original input
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()


def analyze_notes(notes, *, executable=None, timeout=45, tap_marker=-1, cancel_event=None):
    """Calculate Dan, seven skillsets, and strain directly from XDC1.

    Input timestamps are already playback-rate adjusted. For SM/SSC,
    use chart_loader.normalize_chart_notes(...), then
    chart_loader.rate_normalized_notes(...).

    Returns a dictionary with both calibrated Dan values and raw
    engine outputs. XDC1's graph includes no stamina strain, matching
    upstream Daniel 2.x's graph presentation.
    """
    payload, offset = _prepare_input(notes, tap_marker=tap_marker)
    binary = resolve_xdc1_binary(executable)
    command = [str(binary), "--graph"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

    subprocess_started = time.perf_counter()
    if cancel_event is None:
        result = subprocess.run(
            command, input=payload, text=True, capture_output=True,
            timeout=timeout, check=False, creationflags=flags,
        )
    else:
        result = _run_cancellable(command, payload, timeout, flags, cancel_event)
    subprocess_ms = (time.perf_counter() - subprocess_started) * 1000.0
    if result.returncode:
        raise RuntimeError(
            f"XDC1 failed (exit {result.returncode}): "
            f"{result.stderr.strip()[:600]}"
        )
    try:
        output = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise RuntimeError("XDC1 did not produce valid JSON") from exc
    if not isinstance(output, dict):
        raise ValueError("XDC1 JSON result must be an object")

    rating_points = _read_nonnegative_number(output["rating"], "rating")
    rice_points = _read_nonnegative_number(output["rating_rice"], "rating_rice")
    raw_skills = output["skillsets"]
    if not isinstance(raw_skills, dict) or len(raw_skills) != 7:
        raise ValueError("XDC1 must report exactly seven skillsets")
    skill_points = {
        name: _read_nonnegative_number(value, "skillset")
        for name, value in raw_skills.items()
        if isinstance(name, str)
    }
    if len(skill_points) != 7:
        raise ValueError("Invalid XDC1 skillset names")

    grid = output["grid"]
    graph = output["graph"]
    if not isinstance(grid, list) or not isinstance(graph, list):
        raise ValueError("XDC1 grid and graph must be lists")
    if len(grid) != len(graph) or len(grid) < 2:
        raise ValueError("XDC1 returned incompatible graph arrays")
    grid_ms = [float(value) - offset for value in grid]
    if not all(math.isfinite(t) for t in grid_ms):
        raise ValueError("XDC1 returned invalid time coordinates")
    if any(a > b for a, b in zip(grid_ms, grid_ms[1:])):
        raise ValueError("XDC1 returned an unsorted time grid")
    graph_points = [_read_nonnegative_number(p, "graph") for p in graph]

    raw = dan_scale.points_to_raw(rating_points)
    raw_rice = dan_scale.points_to_raw(rice_points)
    skill_raw = {
        name: dan_scale.points_to_raw(p)
        for name, p in skill_points.items()
    }
    strain = [
        dan_scale.points_to_raw(p) / dan_scale.STRAIN_TO_RAW
        for p in graph_points
    ]
    return {
        "subprocess_ms": subprocess_ms,
        "rating": dan_scale.to_dan(raw),
        "rating_rice": dan_scale.to_dan(raw_rice),
        "rating_points": rating_points,
        "rating_rice_points": rice_points,
        "rating_raw": raw,
        "rice": dan_scale.to_dan(raw_rice),
        "skillsets": {
            name: dan_scale.to_dan(raw_value)
            for name, raw_value in skill_raw.items()
        },
        "skillsets_raw": skill_raw,
        "skillsets_points": skill_points,
        "grid": grid_ms,
        "graph_points": graph_points,
        "strain_rested": strain,
    }


def analyze_chart(data, chart=None, *, rate=1.0, include_long_notes=True,
                  executable=None, timeout=45):
    """Convenience entry point for the new 2.0 chart-loader API.

    Does not change the old application calculation loop. Negative song
    times are kept so the adapter can shift them before invoking XDC1.
    """
    import chart_loader

    notes = chart_loader.normalize_chart_notes(data, chart, tap_marker=None)
    rated_notes = chart_loader.rate_normalized_notes(
        notes, rate=rate, include_long_notes=include_long_notes, tap_marker=None,
    )
    return analyze_notes(rated_notes, executable=executable, timeout=timeout,
                         tap_marker=None)
