"""Tests for vj_beat_grid.core — loads core.py directly so the package
__init__ (which imports bpy) is never executed outside Blender."""
import importlib.util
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


class TestOscName:
    @pytest.mark.parametrize("cycle,name", [
        (0.25, "BPM Osc (x0.25)"),
        (0.5, "BPM Osc (x0.5)"),
        (1.0, "BPM Osc (x1)"),
        (8.0, "BPM Osc (x8)"),
    ])
    def test_roundtrip(self, cycle, name):
        assert core.encode_osc_name(cycle) == name
        assert core.parse_osc_name(name) == cycle

    @pytest.mark.parametrize("name", ["Generator", "BPM Osc", "BPM Osc (xfoo)", ""])
    def test_foreign_names_return_none(self, name):
        assert core.parse_osc_name(name) is None
