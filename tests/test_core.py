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
