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
