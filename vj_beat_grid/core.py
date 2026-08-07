# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure beat-grid math for VJ Beat Grid. NO bpy imports — pytest-able standalone.

Ground truth: yt-library gYHcXPa8-Zs ("Framerate, BPM, and Duration for VJ assets").

Two independent loop conditions live here and both must hold for a seamless clip:
  1. the FRAME RANGE tiles      -> is_loop_exact(beats, fpb)
  2. each MOTION closes a cycle -> is_osc_loop_exact(beats, beats_per_cycle)
Condition 2 does not involve fps or BPM at all, which is why a clip can be
frame-perfect and still jump at the seam.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import NamedTuple

TAU = 2.0 * math.pi
_EPS = 1e-6

# "BPM Osc (x1/3 @0.25)" — kind, cycle (ratio or legacy decimal), optional offset.
_TAG_RE = re.compile(
    r"^BPM (?P<kind>Osc|Spin|Step) \(x(?P<cycle>[0-9]+(?:/[0-9]+)?|[0-9]*\.[0-9]+)"
    r"(?: @(?P<offset>-?[0-9]*\.?[0-9]+))?\)$"
)

# Channels whose native unit is radians — one "turn" is TAU there, 1.0 elsewhere.
_ROTATION_TAILS = frozenset((
    "rotation_euler", "delta_rotation_euler", "rotation_axis_angle",
    "rotation_quaternion", "rotation",
))


# --- frame grid --------------------------------------------------------------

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
    """True when beats*fpb is integral — the frame range tiles cleanly."""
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


# --- motion loop-exactness (the seam guard) ----------------------------------

def cycles_in_loop(beats: int, beats_per_cycle: float) -> float:
    """How many full oscillations/turns fit in the loop. Independent of fps."""
    return beats / beats_per_cycle


def is_osc_loop_exact(beats: int, beats_per_cycle: float, eps: float = _EPS) -> bool:
    """True when the motion closes a whole number of cycles over the loop.

    When false the render jumps at the wrap frame: a quarter-cycle remainder
    snaps a full amplitude, and a half-cycle remainder reverses direction
    (sine returns to the same value but travelling the other way, cosine snaps
    peak-to-trough — twice the amplitude).
    """
    c = cycles_in_loop(beats, beats_per_cycle)
    return abs(c - round(c)) <= eps


def suggest_loop_exact_beats(beats: int, beats_per_cycle: float) -> tuple[int, int]:
    """Nearest beat counts below/above that do close whole cycles."""
    c = cycles_in_loop(beats, beats_per_cycle)
    lo = max(1, int(math.floor(c + _EPS)))
    hi = max(1, int(math.ceil(c - _EPS)))
    return (round(lo * beats_per_cycle), round(hi * beats_per_cycle))


def bars_in_loop(beats: int, beats_per_bar: int) -> float:
    return beats / beats_per_bar


def is_bar_aligned(beats: int, beats_per_bar: int) -> bool:
    """True when the loop ends on a bar line rather than mid-bar."""
    return beats % beats_per_bar == 0


# --- musical ratios ----------------------------------------------------------

def parse_ratio(text: str) -> float:
    """'3/2' -> 1.5, '1' -> 1.0, legacy '0.25' -> 0.25. Raises on garbage."""
    try:
        value = float(Fraction(text))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"not a musical ratio: {text!r}") from exc
    if value <= 0:
        raise ValueError(f"ratio must be > 0, got {text!r}")
    return value


def format_ratio(value: float) -> str:
    """1.5 -> '3/2', 0.25 -> '1/4', 1.0 -> '1'. Inverse of parse_ratio."""
    frac = Fraction(value).limit_denominator(64)
    return str(frac.numerator) if frac.denominator == 1 else f"{frac.numerator}/{frac.denominator}"


# --- modifier tags -----------------------------------------------------------

class Tag(NamedTuple):
    kind: str            # "Osc" | "Spin"
    cycle: float         # beats per cycle / per turn
    offset_beats: float  # phase offset in beats


def encode_tag(kind: str, cycle: float, offset_beats: float = 0.0) -> str:
    """Modifier name doubling as our marker and our parameter store.

    The offset is carried here so re-sync can recompute phase from scratch
    instead of reverse-engineering it from radians against the current
    frame_start (which is wrong the moment frame_start moves).
    """
    name = f"BPM {kind} (x{format_ratio(cycle)}"
    if abs(offset_beats) > _EPS:
        name += f" @{offset_beats:g}"
    return name + ")"


def parse_tag(name: str):
    """Return a Tag if the modifier name is ours, else None."""
    m = _TAG_RE.match(name or "")
    if not m:
        return None
    try:
        cycle = parse_ratio(m.group("cycle"))
    except ValueError:
        return None
    offset = float(m.group("offset")) if m.group("offset") else 0.0
    return Tag(m.group("kind"), cycle, offset)


def is_our_tag(name: str) -> bool:
    return parse_tag(name) is not None


def is_rotation_path(data_path: str) -> bool:
    """True when an F-Curve's channel is measured in radians."""
    return (data_path or "").rsplit(".", 1)[-1] in _ROTATION_TAILS


def units_per_turn(data_path: str) -> float:
    """One full revolution expressed in the channel's own units."""
    return TAU if is_rotation_path(data_path) else 1.0


# --- oscillator (Built-in Function modifier) ---------------------------------

def phase_multiplier(bpm: float, fps: int, beats_per_cycle: float) -> float:
    """Built-in Function modifier Phase Multiplier: 2*pi*(1/fps)*(bpm/60),
    divided by beats_per_cycle. Supports any positive rational cycle."""
    return TAU * (1.0 / fps) * (bpm / 60.0) / beats_per_cycle


def phase_offset(offset_beats: float, beats_per_cycle: float,
                 multiplier: float, frame_start: int) -> float:
    """Phase Offset such that phase == the user's offset (in beats) exactly on
    the first downbeat: 2*pi*offset_beats/beats_per_cycle - multiplier*frame_start."""
    return TAU * offset_beats / beats_per_cycle - multiplier * frame_start


# --- continuous spin (linear Generator modifier) -----------------------------

def spin_slope(bpm: float, fps: int, beats_per_turn: float,
               units_per_turn: float = TAU) -> float:
    """Units per frame for a never-reversing spin of one turn per beats_per_turn.

    units_per_turn is TAU for rotation channels (radians) and 1.0 for unitless
    ones (a 0..1 factor, e.g. a shader value that wraps).
    """
    return units_per_turn / (beats_per_turn * frames_per_beat(bpm, fps))


def spin_coefficients(bpm: float, fps: int, beats_per_turn: float,
                      frame_start: int, units_per_turn: float = TAU) -> tuple[float, float]:
    """(c0, slope) for a poly_order=1 Generator: value(f) = c0 + slope*f.

    c0 cancels the slope at frame_start so an additive spin contributes exactly
    zero on the downbeat and rides on top of the channel's own keyframes.
    """
    slope = spin_slope(bpm, fps, beats_per_turn, units_per_turn)
    return (-slope * frame_start, slope)


# --- quantize (Stepped modifier) ---------------------------------------------

def stepped_frame_step(fpb: float, division: float) -> float:
    """Hold length in frames for `division` steps per beat (1 = per beat)."""
    return fpb / division


# --- delivery / readouts ------------------------------------------------------

def clip_seconds(total: int, fps: int) -> float:
    return total / fps


def playback_percent(dj_bpm: float, visual_bpm: float) -> float:
    """The ground-truth trick: a clip authored at visual_bpm plays at this
    percentage to sit on a DJ's tempo. 140 against a 100 BPM clip -> 140%."""
    return 100.0 * dj_bpm / visual_bpm


def clip_basename(stem: str, bpm: float, fps: int, beats: int) -> str:
    """Self-describing filename so a clip carries its own tempo into Resolume."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", (stem or "").strip()).strip("_")
    if not stem:
        stem = "vjloop"
    return f"{stem}_{bpm:g}bpm_{beats}beats_{fps}fps"


# --- cascade ------------------------------------------------------------------

def cascade_offsets(count: int, spread_beats: float, ring: bool = True,
                    reverse: bool = False) -> list[float]:
    """Per-item phase offsets in beats.

    ring=True spreads over spread_beats exclusively (item N would land back on
    the start), which is what makes a cascade loop; ring=False includes the
    endpoint, for a sweep that starts and ends on the beat.
    """
    if count <= 0:
        return []
    if count == 1:
        return [0.0]
    divisor = count if ring else (count - 1)
    offsets = [i * spread_beats / divisor for i in range(count)]
    return list(reversed(offsets)) if reverse else offsets
