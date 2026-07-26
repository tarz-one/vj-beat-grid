"""Pure beat-grid math for VJ Beat Grid. NO bpy imports — pytest-able standalone.

Ground truth: yt-library gYHcXPa8-Zs ("Framerate, BPM, and Duration for VJ assets").
"""
from __future__ import annotations

import math

TAU = 2.0 * math.pi
_EPS = 1e-6


def frames_per_beat(bpm: float, fps: int) -> float:
    """(60 / bpm) * fps. Reference: 100 BPM @ 30 fps -> 18.0."""
    if bpm <= 0:
        raise ValueError(f"bpm must be > 0, got {bpm}")
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    return (60.0 / bpm) * fps


def total_frames(beats: int, fpb: float) -> int:
    """Loop length in frames. Frame range is start .. start + total - 1;
    the wrap frame (start + total) is identical to start — no duplicate."""
    return round(beats * fpb)


def is_loop_exact(beats: int, fpb: float, eps: float = _EPS) -> bool:
    """True when beats*fpb is integral — the loop only breaks when it isn't."""
    total = beats * fpb
    return abs(total - round(total)) <= eps


def beat_frame(start: int, n: int, fpb: float) -> int:
    """Frame of beat n (0-based). Each beat rounds independently, so rounding
    error is <= 0.5 frame and never accumulates."""
    return start + round(n * fpb)


def marker_label(n: int, beats_per_bar: int) -> str:
    """DAW-style position label for beat n (0-based): '1.1', '1.2', ... '2.1'."""
    bar = n // beats_per_bar + 1
    beat = n % beats_per_bar + 1
    return f"{bar}.{beat}"


def beat_indices(beats: int, beats_per_bar: int, bars_only: bool) -> list[int]:
    """Beat indices to mark. bars_only keeps downbeats (every beats_per_bar-th)."""
    if bars_only:
        return list(range(0, beats, beats_per_bar))
    return list(range(beats))
