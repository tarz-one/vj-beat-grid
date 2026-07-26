"""Pure beat-grid math for VJ Beat Grid. NO bpy imports — pytest-able standalone.

Ground truth: yt-library gYHcXPa8-Zs ("Framerate, BPM, and Duration for VJ assets").
"""
from __future__ import annotations

import math
import re

TAU = 2.0 * math.pi
_EPS = 1e-6
_OSC_NAME_RE = re.compile(r"^BPM Osc \(x(?P<cycle>[0-9]*\.?[0-9]+)\)$")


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


def phase_multiplier(bpm: float, fps: int, beats_per_cycle: float) -> float:
    """Built-in Function modifier Phase Multiplier: 2*pi*(1/fps)*(bpm/60),
    divided by beats_per_cycle (powers of 2 stay on the grid)."""
    return TAU * (1.0 / fps) * (bpm / 60.0) / beats_per_cycle


def phase_offset(offset_beats: float, beats_per_cycle: float,
                 multiplier: float, frame_start: int) -> float:
    """Phase Offset such that phase == user offset (in beats) exactly on the
    first downbeat: 2*pi*offset_beats/beats_per_cycle - multiplier*frame_start."""
    return TAU * offset_beats / beats_per_cycle - multiplier * frame_start


def encode_osc_name(beats_per_cycle: float) -> str:
    """Modifier name doubling as our tag + cycle store, e.g. 'BPM Osc (x0.5)'."""
    return f"BPM Osc (x{beats_per_cycle:g})"


def parse_osc_name(name: str):
    """Return beats_per_cycle if the name is ours, else None."""
    m = _OSC_NAME_RE.match(name)
    return float(m.group("cycle")) if m else None
