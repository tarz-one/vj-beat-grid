# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for vj_beat_grid.core — loads core.py directly so the package
__init__ (which imports bpy) is never executed outside Blender."""
import importlib.util
import math
import pathlib
import sys

import pytest

_CORE_PATH = pathlib.Path(__file__).resolve().parents[1] / "vj_beat_grid" / "core.py"


def _load_core():
    spec = importlib.util.spec_from_file_location("vbg_core", _CORE_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vbg_core"] = mod
    spec.loader.exec_module(mod)
    return mod


core = _load_core()


class TestFramesPerBeat:
    def test_reference_case_100bpm_30fps(self):
        assert core.frames_per_beat(100, 30) == 18.0

    def test_fractional_case_128bpm_30fps(self):
        assert core.frames_per_beat(128, 30) == 14.0625

    def test_rejects_nonpositive(self):
        with pytest.raises(ValueError):
            core.frames_per_beat(0, 30)
        with pytest.raises(ValueError):
            core.frames_per_beat(100, 0)


class TestTotals:
    def test_reference_total(self):
        assert core.total_frames(64, 18.0) == 1152

    def test_fractional_fpb_integral_total(self):
        assert core.total_frames(64, 14.0625) == 900

    def test_loop_exact_reference(self):
        assert core.is_loop_exact(64, 18.0)

    def test_loop_exact_fractional_fpb(self):
        assert core.is_loop_exact(64, 14.0625)

    def test_loop_inexact(self):
        assert not core.is_loop_exact(10, 14.0625)  # 140.625


class TestBeatFrames:
    def test_reference_grid_start_1(self):
        # 100 BPM @ 30 fps, start=1: beats 0,1,2,4,63
        for n, expected in [(0, 1), (1, 19), (2, 37), (4, 73), (63, 1135)]:
            assert core.beat_frame(1, n, 18.0) == expected

    def test_fractional_fpb_rounds_per_beat(self):
        # 128 BPM @ 30 fps = 14.0625 f/beat, start=1
        assert core.beat_frame(1, 4, 14.0625) == 57   # 56.25 -> 56
        assert core.beat_frame(1, 63, 14.0625) == 887  # 885.9375 -> 886

    def test_half_even_rounding_is_pinned(self):
        # 8 * 14.0625 = 112.5 exactly; Python round() is half-even -> 112
        assert core.beat_frame(1, 8, 14.0625) == 113

    def test_no_cumulative_drift(self):
        fpb = 14.0625
        for n in range(256):
            ideal = 1 + n * fpb
            assert abs(core.beat_frame(1, n, fpb) - ideal) <= 0.5


class TestMarkerLabels:
    def test_four_four(self):
        assert core.marker_label(0, 4) == "1.1"
        assert core.marker_label(3, 4) == "1.4"
        assert core.marker_label(4, 4) == "2.1"
        assert core.marker_label(63, 4) == "16.4"

    def test_three_four(self):
        assert core.marker_label(3, 3) == "2.1"


class TestBeatIndices:
    def test_every_beat(self):
        assert core.beat_indices(8, 4, bars_only=False) == list(range(8))

    def test_bars_only(self):
        assert core.beat_indices(16, 4, bars_only=True) == [0, 4, 8, 12]


class TestOscillatorMath:
    def test_phase_multiplier_reference(self):
        # 2*pi*(1/30)*(100/60) = 2*pi/18
        assert core.phase_multiplier(100, 30, 1.0) == pytest.approx(0.34906585, abs=1e-8)

    def test_phase_multiplier_halves_with_longer_cycle(self):
        m1 = core.phase_multiplier(100, 30, 1.0)
        m2 = core.phase_multiplier(100, 30, 2.0)
        assert m2 == pytest.approx(m1 / 2)

    def test_phase_multiplier_128(self):
        # 2*pi*(1/30)*(128/60) = 256*pi/1800
        assert core.phase_multiplier(128, 30, 1.0) == pytest.approx(0.4468042885, abs=1e-8)

    def test_phase_offset_zero_on_downbeat_any_start(self):
        # phase at frame_start must be 0 when offset_beats == 0
        for start in (1, 0, 101):
            m = core.phase_multiplier(100, 30, 1.0)
            off = core.phase_offset(0.0, 1.0, m, start)
            assert m * start + off == pytest.approx(0.0, abs=1e-12)

    def test_phase_offset_in_beats(self):
        m = core.phase_multiplier(100, 30, 1.0)
        off = core.phase_offset(0.25, 1.0, m, 1)
        # quarter beat ahead = tau/4 at the downbeat
        assert m * 1 + off == pytest.approx(core.TAU / 4)


# --- oscillator loop-exactness (the seam guard) ------------------------------

class TestOscillatorLoopExactness:
    def test_cycles_in_loop(self):
        assert core.cycles_in_loop(64, 8.0) == 8.0
        assert core.cycles_in_loop(20, 8.0) == 2.5
        assert core.cycles_in_loop(64, 1 / 3) == pytest.approx(192.0)

    def test_powers_of_two_always_divide_64(self):
        for cycle in (0.25, 0.5, 1.0, 2.0, 4.0, 8.0):
            assert core.is_osc_loop_exact(64, cycle)

    @pytest.mark.parametrize("beats,cycle", [(20, 8.0), (14, 8.0), (12, 8.0), (6, 4.0), (5, 2.0)])
    def test_non_divisible_flagged(self, beats, cycle):
        assert not core.is_osc_loop_exact(beats, cycle)

    def test_triplet_cycles_are_loop_exact_on_64(self):
        # 64 / (1/3) = 192, 64 / (2/3) = 96 — both whole
        assert core.is_osc_loop_exact(64, 1 / 3)
        assert core.is_osc_loop_exact(64, 2 / 3)
        # ...but a dotted 3/2-beat cycle is not: 64 / 1.5 = 42.667
        assert not core.is_osc_loop_exact(64, 1.5)

    def test_seam_jump_quantifies_the_break(self):
        """The guard must fire exactly where the rendered loop actually breaks."""
        bpm, fps, start = 100, 30, 1
        for beats, cycle, expect_exact in [(64, 8.0, True), (20, 8.0, False), (14, 8.0, False)]:
            fpb = core.frames_per_beat(bpm, fps)
            total = core.total_frames(beats, fpb)
            m = core.phase_multiplier(bpm, fps, cycle)
            off = core.phase_offset(0.0, cycle, m, start)
            first = math.cos(m * start + off)      # cosine shows the full break
            wrap = math.cos(m * (start + total) + off)
            seam_ok = abs(wrap - first) < 1e-6
            assert seam_ok == expect_exact == core.is_osc_loop_exact(beats, cycle)

    def test_suggest_loop_exact_beats(self):
        # 20 beats @ 8-beat cycle -> nearest whole-cycle lengths are 16 and 24
        assert core.suggest_loop_exact_beats(20, 8.0) == (16, 24)
        # already exact -> both suggestions equal the input
        assert core.suggest_loop_exact_beats(64, 8.0) == (64, 64)

    def test_bar_alignment(self):
        assert core.is_bar_aligned(64, 4)
        assert not core.is_bar_aligned(63, 4)
        assert core.bars_in_loop(63, 4) == pytest.approx(15.75)


# --- musical ratios ----------------------------------------------------------

class TestRatios:
    @pytest.mark.parametrize("text,value", [
        ("1/4", 0.25), ("1/3", 1 / 3), ("3/8", 0.375), ("1/2", 0.5),
        ("2/3", 2 / 3), ("3/4", 0.75), ("1", 1.0), ("4/3", 4 / 3),
        ("3/2", 1.5), ("2", 2.0), ("8/3", 8 / 3), ("3", 3.0), ("8", 8.0),
    ])
    def test_parse_ratio(self, text, value):
        assert core.parse_ratio(text) == pytest.approx(value)

    def test_parse_ratio_accepts_legacy_decimals(self):
        assert core.parse_ratio("0.25") == 0.25
        assert core.parse_ratio("0.5") == 0.5

    def test_parse_ratio_rejects_garbage(self):
        for bad in ("", "x", "1/0", "1/", "a/b"):
            with pytest.raises(ValueError):
                core.parse_ratio(bad)

    @pytest.mark.parametrize("value,text", [
        (0.25, "1/4"), (1 / 3, "1/3"), (0.5, "1/2"), (1.0, "1"),
        (1.5, "3/2"), (2.0, "2"), (8 / 3, "8/3"), (8.0, "8"),
    ])
    def test_format_ratio_roundtrip(self, value, text):
        assert core.format_ratio(value) == text
        assert core.parse_ratio(core.format_ratio(value)) == pytest.approx(value)


# --- modifier tags -----------------------------------------------------------

class TestTags:
    def test_encode_osc_basic(self):
        assert core.encode_tag("Osc", 1.0) == "BPM Osc (x1)"
        assert core.encode_tag("Osc", 0.25) == "BPM Osc (x1/4)"
        assert core.encode_tag("Spin", 4.0) == "BPM Spin (x4)"

    def test_encode_carries_offset_only_when_nonzero(self):
        assert core.encode_tag("Osc", 1.0, 0.0) == "BPM Osc (x1)"
        assert core.encode_tag("Osc", 1.0, 0.25) == "BPM Osc (x1 @0.25)"
        assert core.encode_tag("Osc", 1 / 3, -0.5) == "BPM Osc (x1/3 @-0.5)"

    def test_parse_roundtrip(self):
        for kind, cycle, offset in [("Osc", 1.0, 0.0), ("Osc", 1 / 3, 0.25),
                                    ("Spin", 8.0, -0.5), ("Osc", 1.5, 0.0)]:
            tag = core.parse_tag(core.encode_tag(kind, cycle, offset))
            assert tag is not None
            assert tag.kind == kind
            assert tag.cycle == pytest.approx(cycle)
            assert tag.offset_beats == pytest.approx(offset)

    def test_parses_legacy_decimal_names(self):
        """v0.1.0 wrote 'BPM Osc (x0.25)' — existing .blends must keep working."""
        tag = core.parse_tag("BPM Osc (x0.25)")
        assert tag.kind == "Osc" and tag.cycle == 0.25 and tag.offset_beats == 0.0

    @pytest.mark.parametrize("name", ["Generator", "BPM Osc", "BPM Osc (xfoo)", "",
                                      "BPM Osc (x1).001", "Built-in Function"])
    def test_foreign_names_return_none(self, name):
        assert core.parse_tag(name) is None

    def test_is_ours_helper(self):
        assert core.is_our_tag("BPM Osc (x1)")
        assert core.is_our_tag("BPM Spin (x4)")
        assert core.is_our_tag("BPM Step (x1/2)")
        assert not core.is_our_tag("Noise")

    def test_step_kind_roundtrip(self):
        tag = core.parse_tag(core.encode_tag("Step", 0.5))
        assert tag.kind == "Step" and tag.cycle == 0.5


class TestRotationUnits:
    @pytest.mark.parametrize("path", [
        "rotation_euler", "delta_rotation_euler", "rotation_axis_angle",
        'pose.bones["Bone"].rotation_euler',
        'nodes["Mapping"].inputs[2].default_value.rotation',
    ])
    def test_rotation_paths(self, path):
        assert core.is_rotation_path(path)
        assert core.units_per_turn(path) == pytest.approx(core.TAU)

    @pytest.mark.parametrize("path", ["location", "scale", "energy",
                                      'nodes["Value"].outputs[0].default_value'])
    def test_non_rotation_paths(self, path):
        assert not core.is_rotation_path(path)
        assert core.units_per_turn(path) == 1.0


# --- continuous spin ---------------------------------------------------------

class TestSpin:
    def test_slope_completes_one_turn_per_cycle(self):
        # 100 BPM/30 fps: 4-beat turn = 72 frames per revolution
        fpb = core.frames_per_beat(100, 30)
        slope = core.spin_slope(100, 30, 4.0, core.TAU)
        assert slope * (4.0 * fpb) == pytest.approx(core.TAU)

    def test_coefficients_zero_at_frame_start(self):
        for start in (1, 0, 250):
            c0, slope = core.spin_coefficients(100, 30, 4.0, start, core.TAU)
            assert c0 + slope * start == pytest.approx(0.0, abs=1e-12)

    def test_whole_turns_over_loop_is_the_same_guard(self):
        # 64 beats / 4-beat turn = 16 whole revolutions -> seamless
        assert core.is_osc_loop_exact(64, 4.0)
        c0, slope = core.spin_coefficients(100, 30, 4.0, 1, core.TAU)
        total = core.total_frames(64, core.frames_per_beat(100, 30))
        turns = (slope * total) / core.TAU
        assert turns == pytest.approx(16.0)

    def test_unitless_spin_uses_one_unit_per_turn(self):
        slope = core.spin_slope(100, 30, 1.0, 1.0)
        assert slope * 18.0 == pytest.approx(1.0)


# --- quantize / stepped ------------------------------------------------------

class TestStepped:
    def test_frame_step_is_beat_subdivision(self):
        fpb = core.frames_per_beat(100, 30)   # 18.0
        assert core.stepped_frame_step(fpb, 1.0) == 18.0
        assert core.stepped_frame_step(fpb, 2.0) == 9.0
        assert core.stepped_frame_step(fpb, 4.0) == 4.5

    def test_fractional_fpb_kept_exact(self):
        assert core.stepped_frame_step(14.0625, 2.0) == 7.03125


# --- delivery / readouts -----------------------------------------------------

class TestReadouts:
    def test_clip_seconds(self):
        assert core.clip_seconds(1152, 30) == pytest.approx(38.4)
        assert core.clip_seconds(900, 30) == pytest.approx(30.0)

    def test_playback_percent(self):
        assert core.playback_percent(140, 100) == pytest.approx(140.0)
        assert core.playback_percent(100, 100) == pytest.approx(100.0)
        assert core.playback_percent(70, 100) == pytest.approx(70.0)

    def test_clip_basename_encodes_the_standard(self):
        assert core.clip_basename("logo", 100, 30, 64) == "logo_100bpm_64beats_30fps"
        # fractional BPM keeps its decimals but stays filename-safe
        assert core.clip_basename("my clip", 128.5, 30, 32) == "my_clip_128.5bpm_32beats_30fps"

    def test_clip_basename_falls_back_when_stem_empty(self):
        assert core.clip_basename("", 100, 30, 64) == "vjloop_100bpm_64beats_30fps"


# --- cascade -----------------------------------------------------------------

class TestCascade:
    def test_ring_spread_wraps_evenly(self):
        # 4 objects over 1 beat, ring: 0, .25, .5, .75 (item 4 would land on the downbeat)
        assert core.cascade_offsets(4, 1.0, ring=True) == pytest.approx([0.0, 0.25, 0.5, 0.75])

    def test_endpoint_spread_includes_the_end(self):
        assert core.cascade_offsets(5, 1.0, ring=False) == pytest.approx([0.0, 0.25, 0.5, 0.75, 1.0])

    def test_reverse(self):
        assert core.cascade_offsets(4, 1.0, ring=True, reverse=True) == pytest.approx(
            [0.75, 0.5, 0.25, 0.0])

    def test_single_and_empty(self):
        assert core.cascade_offsets(1, 1.0) == [0.0]
        assert core.cascade_offsets(0, 1.0) == []
