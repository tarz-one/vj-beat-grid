# VJ Beat Grid Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A classic-`bl_info` Blender add-on that turns BPM / fps / beats into a loop-exact scene (fps, frame range, DAW-named beat markers) with one-click BPM-locked F-Curve oscillators.

**Architecture:** Python package `vj_beat_grid/` with a bpy-free `core.py` (all beat math, pytest-covered), thin `operators.py` / `ui.py` on top, registered from `__init__.py`. Blender-side behavior is verified live against Bryan's running Blender through the Blender MCP (`mcp__Blender__execute_blender_code`), using assert scripts written *before* the implementation they test.

**Tech Stack:** Python 3.11+, pytest, Blender 3.6+ Python API (`bpy`), Blender MCP for live install/verification. No third-party runtime deps.

**Spec:** `docs/superpowers/specs/2026-07-26-vj-beat-grid-design.md` (approved).

## Global Constraints

- Package dir `vj_beat_grid/`, add-on name `"VJ Beat Grid"`, `bl_info["blender"] = (3, 6, 0)`, `category "Animation"`.
- Operator idnames: `bpm_grid.generate`, `bpm_grid.clear_markers`, `bpm_grid.add_oscillator`, `bpm_grid.remove_oscillator`.
- `core.py` MUST NOT import `bpy` (pytest runs without Blender).
- Formulas (verbatim from spec): `fpb = (60/bpm) × fps`; range `start … start + round(beats×fpb) − 1`; beat n at `start + round(n × fpb)`; `m = 2π(1/fps)(bpm/60) ÷ beats_per_cycle`; phase offset `2π·offset_beats ÷ beats_per_cycle − m·frame_start`.
- Defaults: 100 BPM / 30 fps / 64 beats / 4 beats-per-bar; marker names DAW-style `bar.beat`; density Every Beat / Bars Only.
- Rounding is Python `round()` (banker's/half-even) — pinned by test, do not change to `floor(x+0.5)`.
- Generated markers tracked in a hidden scene string prop as JSON `[[name, frame], …]`; Clear/regenerate touch only tracked markers.
- Oscillator modifiers are `FNGENERATOR`, named `BPM Osc (x<cycle>)` (e.g. `BPM Osc (x0.5)`); the name is the re-sync tag.
- All commits: end message with `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>` (repo convention from session).
- MCP scripts run in Bryan's live Blender — never delete or modify pre-existing scene data other than what the spec says (fps, frame range, our markers, our modifiers).

---

### Task 1: Repo scaffold + core math (fpb / totals / loop-exactness)

**Files:**
- Create: `.gitignore`, `vj_beat_grid/core.py`, `tests/test_core.py`

**Interfaces:**
- Produces: `frames_per_beat(bpm: float, fps: int) -> float`, `total_frames(beats: int, fpb: float) -> int`, `is_loop_exact(beats: int, fpb: float, eps: float = 1e-6) -> bool`. Also the test-side loader pattern (`_load_core()`) reused by later test additions.

- [ ] **Step 1: Write `.gitignore`**

```gitignore
__pycache__/
*.pyc
.pytest_cache/
dist/
```

- [ ] **Step 2: Write the failing tests**

`tests/test_core.py`:

```python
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /Users/tarz/blender-plugin-dev && python3 -m pytest tests/test_core.py -v`
Expected: collection error / failures — `core.py` does not exist yet.

- [ ] **Step 4: Write minimal implementation**

`vj_beat_grid/core.py`:

```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_core.py -v`
Expected: 8 passed.

- [ ] **Step 6: Commit**

```bash
git add .gitignore vj_beat_grid/core.py tests/test_core.py
git commit -m "feat: core beat math — frames per beat, totals, loop exactness"
```

---

### Task 2: Grid functions — beat frames, DAW labels, density

**Files:**
- Modify: `vj_beat_grid/core.py` (append)
- Modify: `tests/test_core.py` (append)

**Interfaces:**
- Consumes: `frames_per_beat` from Task 1.
- Produces: `beat_frame(start: int, n: int, fpb: float) -> int`, `marker_label(n: int, beats_per_bar: int) -> str`, `beat_indices(beats: int, beats_per_bar: int, bars_only: bool) -> list[int]`.

- [ ] **Step 1: Append failing tests to `tests/test_core.py`**

```python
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
```

- [ ] **Step 2: Run to verify the new tests fail**

Run: `python3 -m pytest tests/test_core.py -v`
Expected: prior 8 pass, new tests error with `AttributeError: module 'vbg_core' has no attribute 'beat_frame'`.

- [ ] **Step 3: Append implementation to `vj_beat_grid/core.py`**

```python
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
```

- [ ] **Step 4: Run tests to verify all pass**

Run: `python3 -m pytest tests/test_core.py -v`
Expected: 16 passed.

- [ ] **Step 5: Commit**

```bash
git add vj_beat_grid/core.py tests/test_core.py
git commit -m "feat: beat-frame grid, DAW bar.beat labels, density filter"
```

---

### Task 3: Oscillator math + modifier-name tag

**Files:**
- Modify: `vj_beat_grid/core.py` (append)
- Modify: `tests/test_core.py` (append)

**Interfaces:**
- Produces: `phase_multiplier(bpm: float, fps: int, beats_per_cycle: float) -> float`, `phase_offset(offset_beats: float, beats_per_cycle: float, multiplier: float, frame_start: int) -> float`, `encode_osc_name(beats_per_cycle: float) -> str`, `parse_osc_name(name: str) -> float | None`. Task 6 relies on all four exactly as named.

- [ ] **Step 1: Append failing tests to `tests/test_core.py`**

```python
class TestOscillatorMath:
    def test_phase_multiplier_reference(self):
        # 2*pi*(1/30)*(100/60) = 2*pi/18
        assert core.phase_multiplier(100, 30, 1.0) == pytest.approx(0.34906585, abs=1e-8)

    def test_phase_multiplier_halves_with_longer_cycle(self):
        m1 = core.phase_multiplier(100, 30, 1.0)
        m2 = core.phase_multiplier(100, 30, 2.0)
        assert m2 == pytest.approx(m1 / 2)

    def test_phase_multiplier_128(self):
        assert core.phase_multiplier(128, 30, 1.0) == pytest.approx(0.44680430, abs=1e-8)

    def test_phase_offset_zero_on_downbeat_any_start(self):
        # phase at frame_start must be 0 when offset_beats == 0
        for start in (1, 0, 101):
            m = core.phase_multiplier(100, 30, 1.0)
            off = core.phase_offset(0.0, 1.0, m, start)
            assert m * start + off == pytest.approx(0.0)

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
```

- [ ] **Step 2: Run to verify the new tests fail**

Run: `python3 -m pytest tests/test_core.py -v`
Expected: prior 16 pass, new tests error on missing attributes.

- [ ] **Step 3: Append implementation to `vj_beat_grid/core.py`**

```python
import re

_OSC_NAME_RE = re.compile(r"^BPM Osc \(x(?P<cycle>[0-9]*\.?[0-9]+)\)$")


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
```

(Note: place `import re` at the top of the file with the existing imports, not mid-file.)

- [ ] **Step 4: Run tests to verify all pass**

Run: `python3 -m pytest tests/test_core.py -v`
Expected: 29 passed.

- [ ] **Step 5: Commit**

```bash
git add vj_beat_grid/core.py tests/test_core.py
git commit -m "feat: oscillator phase math and modifier name tag"
```

---

### Task 4: Blender package skeleton — settings, panels, live install

**Files:**
- Create: `vj_beat_grid/__init__.py`, `vj_beat_grid/ui.py`, `scripts/build_zip.sh`, `scripts/mcp_verify_install.py`

**Interfaces:**
- Consumes: `core.frames_per_beat`, `core.total_frames`, `core.is_loop_exact` (Task 1).
- Produces: `Scene.bpm_grid` PropertyGroup (`bpm`, `fps`, `beats`, `beats_per_bar`, `marker_density`, `osc_beats_per_cycle`, `osc_waveform`, `osc_amplitude`, `osc_offset_beats`, `osc_use_current_midpoint`, `generated_markers`); panels `VJBG_PT_grid_view3d` / `VJBG_PT_grid_graph`; `_addon_prefix()` registration pattern. Tasks 5–6 add operators/menus into this `__init__.py`.

- [ ] **Step 1: Write the verification script (the "failing test")**

`scripts/mcp_verify_install.py` — to be pasted into `mcp__Blender__execute_blender_code`:

```python
import bpy
ok = []
ok.append(("addon enabled", "vj_beat_grid" in bpy.context.preferences.addons))
ok.append(("scene settings", hasattr(bpy.context.scene, "bpm_grid")))
g = getattr(bpy.context.scene, "bpm_grid", None)
if g:
    ok.append(("default bpm 100", abs(g.bpm - 100.0) < 1e-9))
    ok.append(("default fps 30", g.fps == 30))
    ok.append(("default beats 64", g.beats == 64))
    ok.append(("default bpb 4", g.beats_per_bar == 4))
panels = [c.__name__ for c in bpy.types.Panel.__subclasses__() if c.__name__.startswith("VJBG_PT")]
ok.append(("both panels registered", {"VJBG_PT_grid_view3d", "VJBG_PT_grid_graph"} <= set(panels)))
print("\n".join(f"{'PASS' if v else 'FAIL'}: {k}" for k, v in ok))
print("BLENDER:", bpy.app.version_string)
```

- [ ] **Step 2: Run it via MCP to verify it fails**

Run `mcp__Blender__execute_blender_code` with the script.
Expected: `FAIL: addon enabled` (nothing installed yet). Also note the printed Blender version — if it is 5.x, flag to Bryan before continuing (spec targets 3.6–4.5 APIs; `action.fcurves` access in Task 6 would need the slotted-action channelbag API instead).

- [ ] **Step 3: Write `vj_beat_grid/ui.py`**

```python
import bpy

from . import core


def _draw_grid(layout, g):
    box = layout.box()
    box.label(text="Grid", icon="TIME")
    col = box.column(align=True)
    col.prop(g, "bpm")
    col.prop(g, "fps")
    col.prop(g, "beats")
    col.prop(g, "beats_per_bar")
    box.prop(g, "marker_density", text="Markers")

    fpb = core.frames_per_beat(g.bpm, g.fps)
    total = core.total_frames(g.beats, fpb)
    box.label(text=f"{fpb:.4g} f/beat · {total} frames")
    if not core.is_loop_exact(g.beats, fpb):
        box.label(text=f"Loop inexact: {g.beats * fpb:.3f} frames", icon="ERROR")

    row = box.row(align=True)
    row.operator("bpm_grid.generate", text="Generate")
    row.operator("bpm_grid.clear_markers", text="Clear")


def _draw_osc(layout, g):
    box = layout.box()
    box.label(text="Oscillator", icon="FCURVE")
    col = box.column(align=True)
    col.prop(g, "osc_beats_per_cycle", text="Cycle")
    col.prop(g, "osc_waveform", text="Wave")
    col.prop(g, "osc_amplitude", text="Amplitude")
    col.prop(g, "osc_offset_beats", text="Offset (beats)")
    box.prop(g, "osc_use_current_midpoint")
    box.label(text="Right-click a property, or")
    box.label(text="Graph Editor ▸ Channel menu")


class _GridPanelMixin:
    bl_label = "VJ Beat Grid"
    bl_category = "Beat Grid"
    bl_region_type = "UI"

    def draw(self, context):
        g = context.scene.bpm_grid
        _draw_grid(self.layout, g)
        _draw_osc(self.layout, g)


class VJBG_PT_grid_view3d(_GridPanelMixin, bpy.types.Panel):
    bl_idname = "VJBG_PT_grid_view3d"
    bl_space_type = "VIEW_3D"


class VJBG_PT_grid_graph(_GridPanelMixin, bpy.types.Panel):
    bl_idname = "VJBG_PT_grid_graph"
    bl_space_type = "GRAPH_EDITOR"


CLASSES = (VJBG_PT_grid_view3d, VJBG_PT_grid_graph)
```

Note: in Task 4, `bpm_grid.generate` / `bpm_grid.clear_markers` don't exist yet — the buttons draw grayed-out in Blender, which is fine and expected until Task 5.

- [ ] **Step 4: Write `vj_beat_grid/__init__.py`**

```python
bl_info = {
    "name": "VJ Beat Grid",
    "author": "Bryan (tarz) + Claude",
    "version": (0, 1, 0),
    "blender": (3, 6, 0),
    "location": "3D View & Graph Editor sidebar ▸ Beat Grid",
    "description": "BPM-synced scene setup: beat grid markers, loop-exact "
                   "frame range, BPM-locked F-Curve oscillators",
    "category": "Animation",
}

import bpy

from . import ui


class VJBGSettings(bpy.types.PropertyGroup):
    bpm: bpy.props.FloatProperty(
        name="BPM", default=100.0, min=1.0, soft_max=300.0, precision=2,
        description="Visual BPM of the loop (render standard: 100)")
    fps: bpy.props.IntProperty(
        name="FPS", default=30, min=1, soft_max=120,
        description="Scene frame rate to apply (integer rates only)")
    beats: bpy.props.IntProperty(
        name="Beats", default=64, min=1, soft_max=512,
        description="Loop length in beats (powers of 2 recommended)")
    beats_per_bar: bpy.props.IntProperty(
        name="Beats/Bar", default=4, min=1, soft_max=16,
        description="Time signature numerator for bar.beat marker names")
    marker_density: bpy.props.EnumProperty(
        name="Marker Density",
        items=[("EVERY_BEAT", "Every Beat", "Marker on every beat"),
               ("BARS_ONLY", "Bars Only", "Marker on bar downbeats only")],
        default="EVERY_BEAT")
    osc_beats_per_cycle: bpy.props.EnumProperty(
        name="Beats per Cycle",
        items=[("0.25", "1/4 beat", ""), ("0.5", "1/2 beat", ""),
               ("1", "1 beat", ""), ("2", "2 beats", ""),
               ("4", "4 beats", ""), ("8", "8 beats", "")],
        default="1",
        description="Length of one full oscillation, in beats")
    osc_waveform: bpy.props.EnumProperty(
        name="Waveform",
        items=[("SIN", "Sine", ""), ("COS", "Cosine", "")],
        default="SIN")
    osc_amplitude: bpy.props.FloatProperty(
        name="Amplitude", default=1.0, precision=3)
    osc_offset_beats: bpy.props.FloatProperty(
        name="Offset (beats)", default=0.0, precision=3,
        description="Phase offset in beats")
    osc_use_current_midpoint: bpy.props.BoolProperty(
        name="Oscillate around current value", default=True,
        description="Use the property's current value as the oscillation midpoint")
    generated_markers: bpy.props.StringProperty(
        name="Generated Markers", default="", options={"HIDDEN"},
        description="Internal JSON registry of markers created by Generate")


_CLASSES = (VJBGSettings,) + ui.CLASSES


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bpm_grid = bpy.props.PointerProperty(type=VJBGSettings)


def unregister():
    del bpy.types.Scene.bpm_grid
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
```

- [ ] **Step 5: Write `scripts/build_zip.sh`**

```bash
#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/vj_beat_grid.zip
zip -r dist/vj_beat_grid.zip vj_beat_grid -x '*__pycache__*' -x '*.pyc'
echo "built dist/vj_beat_grid.zip"
```

Then: `chmod +x scripts/build_zip.sh && scripts/build_zip.sh`

- [ ] **Step 6: Install into the running Blender via MCP**

Run `mcp__Blender__execute_blender_code` with:

```python
import bpy
bpy.ops.preferences.addon_install(
    filepath="/Users/tarz/blender-plugin-dev/dist/vj_beat_grid.zip", overwrite=True)
bpy.ops.preferences.addon_enable(module="vj_beat_grid")
print("installed+enabled")
```

- [ ] **Step 7: Re-run `scripts/mcp_verify_install.py` via MCP**

Expected: every line `PASS`.

- [ ] **Step 8: Commit**

```bash
git add vj_beat_grid/__init__.py vj_beat_grid/ui.py scripts/
git commit -m "feat: add-on skeleton — settings, sidebar panels, live install verified"
```

---

### Task 5: Generate / Clear operators

**Files:**
- Create: `vj_beat_grid/operators.py`, `scripts/mcp_verify_generate.py`
- Modify: `vj_beat_grid/__init__.py` (import + register operators)

**Interfaces:**
- Consumes: `core.frames_per_beat/total_frames/is_loop_exact/beat_frame/marker_label/beat_indices/parse_osc_name/phase_multiplier/phase_offset`; `Scene.bpm_grid` (Task 4).
- Produces: operators `bpm_grid.generate`, `bpm_grid.clear_markers`; helpers `_tracked_markers(scene) -> list`, `_resync_oscillators(scene) -> int` (Task 6's add-oscillator relies on `_resync_oscillators` staying compatible with modifiers it creates).

- [ ] **Step 1: Write the verification script (the "failing test")**

`scripts/mcp_verify_generate.py`:

```python
import bpy, json
s = bpy.context.scene
g = s.bpm_grid
g.bpm, g.fps, g.beats, g.beats_per_bar = 100.0, 30, 64, 4
g.marker_density = "EVERY_BEAT"
pre_user = s.timeline_markers.new("HANDS_OFF", frame=5000)  # must survive
bpy.ops.bpm_grid.generate()
ms = {m.name: m.frame for m in s.timeline_markers}
checks = [
    ("fps", s.render.fps == 30 and abs(s.render.fps_base - 1.0) < 1e-9),
    ("range", (s.frame_start, s.frame_end) == (1, 1152)),
    ("marker 1.1", ms.get("1.1") == 1),
    ("marker 1.2", ms.get("1.2") == 19),
    ("marker 2.1", ms.get("2.1") == 73),
    ("marker 16.4", ms.get("16.4") == 1135),
    ("count 64 + user", len(s.timeline_markers) == 65),
    ("user marker intact", ms.get("HANDS_OFF") == 5000),
    ("registry", len(json.loads(g.generated_markers)) == 64),
]
# regenerate at new BPM — markers move, no duplicates, user marker still there
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
ms2 = {m.name: m.frame for m in s.timeline_markers}
checks += [
    ("re-range 900", (s.frame_start, s.frame_end) == (1, 900)),
    ("re-marker 2.1", ms2.get("2.1") == 57),   # 1 + round(4*14.0625)
    ("re-marker 16.4", ms2.get("16.4") == 887),
    ("re-count", len(s.timeline_markers) == 65),
    ("user survives regen", ms2.get("HANDS_OFF") == 5000),
]
bpy.ops.bpm_grid.clear_markers()
checks += [
    ("clear leaves user marker", [m.name for m in s.timeline_markers] == ["HANDS_OFF"]),
]
s.timeline_markers.remove(pre_user)
print("\n".join(f"{'PASS' if v else 'FAIL'}: {k}" for k, v in checks))
```

- [ ] **Step 2: Run it via MCP to verify it fails**

Expected: `AttributeError`-style failure on `bpy.ops.bpm_grid.generate` (operator not registered).

- [ ] **Step 3: Write `vj_beat_grid/operators.py` (Generate/Clear portion)**

```python
import json

import bpy

from . import core


def _tracked_markers(scene):
    raw = scene.bpm_grid.generated_markers
    return json.loads(raw) if raw else []


def _remove_tracked(scene):
    tracked = {(name, frame) for name, frame in _tracked_markers(scene)}
    if tracked:
        for m in list(scene.timeline_markers):
            if (m.name, m.frame) in tracked:
                scene.timeline_markers.remove(m)
    scene.bpm_grid.generated_markers = ""


def _resync_oscillators(scene):
    """Recompute phase multiplier/offset of every tagged modifier for the
    scene's current bpm/fps. Preserves each modifier's user phase offset:
    user_off = old_offset + old_mult * start; new_offset = user_off - new_mult * start.
    Amplitude and midpoint are user choices — untouched. Returns count."""
    g = scene.bpm_grid
    start = scene.frame_start
    n = 0
    for action in bpy.data.actions:
        for fc in action.fcurves:
            for mod in fc.modifiers:
                cycle = core.parse_osc_name(mod.name)
                if cycle is None or mod.type != "FNGENERATOR":
                    continue
                user_off = mod.phase_offset + mod.phase_multiplier * start
                mod.phase_multiplier = core.phase_multiplier(g.bpm, g.fps, cycle)
                mod.phase_offset = user_off - mod.phase_multiplier * start
                n += 1
    return n


class VJBG_OT_generate(bpy.types.Operator):
    """Set scene fps + loop-exact frame range, generate beat/bar markers, and
    re-sync all BPM oscillators to the current BPM"""
    bl_idname = "bpm_grid.generate"
    bl_label = "Generate Beat Grid"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        fpb = core.frames_per_beat(g.bpm, g.fps)
        total = core.total_frames(g.beats, fpb)

        scene.render.fps = g.fps
        scene.render.fps_base = 1.0
        start = scene.frame_start
        scene.frame_end = start + total - 1

        _remove_tracked(scene)
        created = []
        bars_only = g.marker_density == "BARS_ONLY"
        for n in core.beat_indices(g.beats, g.beats_per_bar, bars_only):
            name = core.marker_label(n, g.beats_per_bar)
            frame = core.beat_frame(start, n, fpb)
            scene.timeline_markers.new(name, frame=frame)
            created.append([name, frame])
        g.generated_markers = json.dumps(created)

        synced = _resync_oscillators(scene)

        if not core.is_loop_exact(g.beats, fpb):
            self.report({"WARNING"},
                        f"Loop inexact: {g.beats * fpb:.3f} frames — "
                        f"clip will not loop seamlessly")
        else:
            self.report({"INFO"},
                        f"{len(created)} markers, {total} frames"
                        + (f", {synced} oscillator(s) re-synced" if synced else ""))
        return {"FINISHED"}


class VJBG_OT_clear_markers(bpy.types.Operator):
    """Remove only the markers created by Generate (yours are untouched)"""
    bl_idname = "bpm_grid.clear_markers"
    bl_label = "Clear Beat Markers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        count = len(_tracked_markers(context.scene))
        if not count:
            self.report({"INFO"}, "No generated markers to clear")
            return {"CANCELLED"}
        _remove_tracked(context.scene)
        self.report({"INFO"}, f"Removed {count} generated markers")
        return {"FINISHED"}


CLASSES = (VJBG_OT_generate, VJBG_OT_clear_markers)
```

- [ ] **Step 4: Register operators in `vj_beat_grid/__init__.py`**

Change the import line and `_CLASSES` tuple to:

```python
from . import operators, ui
```

```python
_CLASSES = (VJBGSettings,) + operators.CLASSES + ui.CLASSES
```

(Everything else in `__init__.py` stays exactly as written in Task 4.)

- [ ] **Step 5: Rebuild, reinstall, re-run the verification script**

```bash
scripts/build_zip.sh
```

Then via MCP (reinstall pattern — reused for every later task):

```python
import bpy
bpy.ops.preferences.addon_disable(module="vj_beat_grid")
bpy.ops.preferences.addon_install(
    filepath="/Users/tarz/blender-plugin-dev/dist/vj_beat_grid.zip", overwrite=True)
bpy.ops.preferences.addon_enable(module="vj_beat_grid")
print("reinstalled")
```

Then run `scripts/mcp_verify_generate.py` via MCP.
Expected: every line `PASS`. If a marker line fails, print the first 6 actual markers (`sorted((m.frame, m.name) for m in s.timeline_markers)[:6]`) and compare against `core.beat_frame` by hand before touching code.

- [ ] **Step 6: Run pytest to confirm no core regressions**

Run: `python3 -m pytest tests/test_core.py -q`
Expected: 29 passed.

- [ ] **Step 7: Commit**

```bash
git add vj_beat_grid/operators.py vj_beat_grid/__init__.py scripts/mcp_verify_generate.py
git commit -m "feat: Generate/Clear operators — loop-exact range, tracked markers, osc re-sync"
```

---

### Task 6: Oscillator operators + both menu entry points

**Files:**
- Modify: `vj_beat_grid/operators.py` (append oscillator code)
- Modify: `vj_beat_grid/__init__.py` (menu append/remove)
- Create: `scripts/mcp_verify_oscillator.py`

**Interfaces:**
- Consumes: `core.phase_multiplier/phase_offset/encode_osc_name/parse_osc_name`; `_resync_oscillators` (Task 5); `Scene.bpm_grid` osc props (Task 4).
- Produces: operators `bpm_grid.add_oscillator`, `bpm_grid.remove_oscillator`; helper `apply_oscillator_to_fcurve(fc, g, scene, midpoint)` (used by MCP verification directly); menu draw funcs `menu_button_context`, `menu_graph_channel` exported from `operators.py`.

- [ ] **Step 1: Write the verification script (the "failing test")**

`scripts/mcp_verify_oscillator.py`:

```python
import bpy, math
import vj_beat_grid.operators as vops
import vj_beat_grid.core as vcore

s = bpy.context.scene
g = s.bpm_grid
g.bpm, g.fps, g.beats = 100.0, 30, 64
g.osc_beats_per_cycle, g.osc_waveform = "1", "SIN"
g.osc_amplitude, g.osc_offset_beats, g.osc_use_current_midpoint = 0.5, 0.0, True

obj = bpy.data.objects.get("VJBG_TestEmpty")
if obj is None:
    obj = bpy.data.objects.new("VJBG_TestEmpty", None)
    s.collection.objects.link(obj)
obj.location.z = 2.0
obj.keyframe_insert("location", index=2, frame=s.frame_start)
fc = next(c for c in obj.animation_data.action.fcurves
          if c.data_path == "location" and c.array_index == 2)

mod = vops.apply_oscillator_to_fcurve(fc, g, s, midpoint=obj.location.z)
checks = [
    ("type", mod.type == "FNGENERATOR"),
    ("name tag", vcore.parse_osc_name(mod.name) == 1.0),
    ("function", mod.function == "SIN"),
    ("amplitude", abs(mod.amplitude - 0.5) < 1e-9),
    ("midpoint", abs(mod.value_offset - 2.0) < 1e-9),
    ("multiplier", abs(mod.phase_multiplier - 0.34906585) < 1e-7),
    ("downbeat phase 0", abs(mod.phase_multiplier * s.frame_start + mod.phase_offset) < 1e-9),
]
# re-sync on BPM change via Generate
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
checks += [
    ("resynced multiplier", abs(mod.phase_multiplier - 0.44680430) < 1e-7),
    ("resynced downbeat phase 0", abs(mod.phase_multiplier * s.frame_start + mod.phase_offset) < 1e-9),
]
# remove via operator on this curve (Graph Editor path uses selection; call helper-level removal)
removed = vops.remove_oscillators_from_fcurve(fc)
checks += [("removed", removed == 1 and not any(
    vcore.parse_osc_name(m.name) for m in fc.modifiers))]
# menu draw functions registered
checks += [
    ("button menu appended", any(getattr(f, "__name__", "") == "menu_button_context"
        for f in bpy.types.UI_MT_button_context_menu.draw._draw_funcs)),
    ("graph menu appended", any(getattr(f, "__name__", "") == "menu_graph_channel"
        for f in bpy.types.GRAPH_MT_channel.draw._draw_funcs)),
]
print("\n".join(f"{'PASS' if v else 'FAIL'}: {k}" for k, v in checks))
# cleanup test object
bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.bpm_grid.clear_markers()
```

- [ ] **Step 2: Run it via MCP to verify it fails**

Expected: `AttributeError: module 'vj_beat_grid.operators' has no attribute 'apply_oscillator_to_fcurve'`.

- [ ] **Step 3: Append oscillator code to `vj_beat_grid/operators.py`**

```python
def apply_oscillator_to_fcurve(fc, g, scene, midpoint):
    """Add (or replace) our FNGENERATOR on fc using panel settings g.
    Returns the modifier."""
    remove_oscillators_from_fcurve(fc)
    cycle = float(g.osc_beats_per_cycle)
    mod = fc.modifiers.new("FNGENERATOR")
    mod.name = core.encode_osc_name(cycle)
    mod.function = g.osc_waveform
    mod.use_additive = False
    mod.amplitude = g.osc_amplitude
    mod.value_offset = midpoint if g.osc_use_current_midpoint else 0.0
    mod.phase_multiplier = core.phase_multiplier(g.bpm, g.fps, cycle)
    mod.phase_offset = core.phase_offset(
        g.osc_offset_beats, cycle, mod.phase_multiplier, scene.frame_start)
    return mod


def remove_oscillators_from_fcurve(fc):
    """Remove all our tagged modifiers from fc. Returns count removed."""
    ours = [m for m in fc.modifiers if core.parse_osc_name(m.name) is not None]
    for m in ours:
        fc.modifiers.remove(m)
    return len(ours)


def _resolve_button_target(context):
    """From a right-clicked property button, return (id_data, full_path, index)
    or None. Handles context.property returning either the owning ID or a
    sub-struct, and either a bare identifier or a full-from-ID data path."""
    prop = getattr(context, "property", None)
    if not prop:
        return None
    ptr, path, index = prop
    if isinstance(ptr, bpy.types.ID):
        return ptr, path, index
    id_data = ptr.id_data
    if id_data is None:
        return None
    try:
        full_path = ptr.path_from_id(path)
    except ValueError:
        full_path = path  # path was already full-from-ID
    return id_data, full_path, index


def _button_target_fcurves(context, create=False):
    """F-Curves for the right-clicked property. With create=True, inserts a
    baseline keyframe first when the property has no animation."""
    target = _resolve_button_target(context)
    if target is None:
        return None, []
    id_data, path, index = target
    def _find():
        ad = id_data.animation_data
        if not ad or not ad.action:
            return []
        return [fc for fc in ad.action.fcurves
                if fc.data_path == path and (index < 0 or fc.array_index == index)]
    found = _find()
    if not found and create:
        try:
            id_data.keyframe_insert(data_path=path, index=index)
        except (RuntimeError, TypeError):
            return (id_data, path, index), []
        found = _find()
    return (id_data, path, index), found


def _current_value(id_data, path, index):
    try:
        val = id_data.path_resolve(path)
    except ValueError:
        return 0.0
    if index >= 0:
        try:
            return float(val[index])
        except TypeError:
            pass
    try:
        return float(val)
    except TypeError:
        return 0.0


class VJBG_OT_add_oscillator(bpy.types.Operator):
    """Add a BPM-locked oscillator (Built-in Function modifier) to this
    property / the selected F-Curves"""
    bl_idname = "bpm_grid.add_oscillator"
    bl_label = "Add BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        area = context.area.type if context.area else ""
        applied = 0
        if area == "GRAPH_EDITOR":
            fcurves = list(context.selected_editable_fcurves or [])
            if not fcurves:
                self.report({"INFO"}, "No F-Curves selected in the Graph Editor")
                return {"CANCELLED"}
            frame = scene.frame_current
            for fc in fcurves:
                apply_oscillator_to_fcurve(fc, g, scene, midpoint=fc.evaluate(frame))
                applied += 1
        else:
            target, fcurves = _button_target_fcurves(context, create=True)
            if target is None:
                self.report({"ERROR"}, "No property under the cursor")
                return {"CANCELLED"}
            if not fcurves:
                self.report({"ERROR"}, "Property is not animatable")
                return {"CANCELLED"}
            id_data, path, index = target
            for fc in fcurves:
                mid = _current_value(id_data, path, fc.array_index if index < 0 else index)
                apply_oscillator_to_fcurve(fc, g, scene, midpoint=mid)
                applied += 1
        self.report({"INFO"}, f"BPM oscillator on {applied} channel(s)")
        return {"FINISHED"}


class VJBG_OT_remove_oscillator(bpy.types.Operator):
    """Remove BPM oscillator(s) from this property / the selected F-Curves"""
    bl_idname = "bpm_grid.remove_oscillator"
    bl_label = "Remove BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        area = context.area.type if context.area else ""
        if area == "GRAPH_EDITOR":
            fcurves = list(context.selected_editable_fcurves or [])
        else:
            _target, fcurves = _button_target_fcurves(context, create=False)
        removed = sum(remove_oscillators_from_fcurve(fc) for fc in fcurves)
        if not removed:
            self.report({"INFO"}, "No BPM oscillators found here")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Removed {removed} BPM oscillator(s)")
        return {"FINISHED"}


def menu_button_context(self, context):
    if getattr(context, "property", None):
        layout = self.layout
        layout.separator()
        layout.operator(VJBG_OT_add_oscillator.bl_idname, icon="FCURVE")
        layout.operator(VJBG_OT_remove_oscillator.bl_idname)


def menu_graph_channel(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(VJBG_OT_add_oscillator.bl_idname, icon="FCURVE")
    layout.operator(VJBG_OT_remove_oscillator.bl_idname)
```

Also extend the CLASSES tuple at the end of `operators.py` to:

```python
CLASSES = (VJBG_OT_generate, VJBG_OT_clear_markers,
           VJBG_OT_add_oscillator, VJBG_OT_remove_oscillator)
```

- [ ] **Step 4: Append/remove menus in `vj_beat_grid/__init__.py`**

Replace `register()`/`unregister()` with:

```python
def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bpm_grid = bpy.props.PointerProperty(type=VJBGSettings)
    bpy.types.UI_MT_button_context_menu.append(operators.menu_button_context)
    bpy.types.GRAPH_MT_channel.append(operators.menu_graph_channel)


def unregister():
    bpy.types.GRAPH_MT_channel.remove(operators.menu_graph_channel)
    bpy.types.UI_MT_button_context_menu.remove(operators.menu_button_context)
    del bpy.types.Scene.bpm_grid
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
```

- [ ] **Step 5: Rebuild, reinstall (same MCP pattern as Task 5 Step 5), run `scripts/mcp_verify_oscillator.py`**

Expected: every line `PASS`. Known adaptation point: if `bpy.types.UI_MT_button_context_menu` does not exist in Bryan's Blender build (it is created on demand in some versions), define the menu class fallback — but check first; in Blender 3.6+ it exists as an RNA menu. If the `_draw_funcs` introspection lines fail while the menus actually work, replace those two checks with a manual right-click check by Bryan and note it in the task summary.

- [ ] **Step 6: Run pytest once more**

Run: `python3 -m pytest tests/test_core.py -q`
Expected: 29 passed.

- [ ] **Step 7: Commit**

```bash
git add vj_beat_grid/operators.py vj_beat_grid/__init__.py scripts/mcp_verify_oscillator.py
git commit -m "feat: BPM oscillator add/remove — property right-click + Graph Editor entry points"
```

---

### Task 7: End-to-end scenario, screenshot proof, README

**Files:**
- Create: `README.md`, `scripts/mcp_e2e.py`

**Interfaces:**
- Consumes: everything registered by Tasks 4–6.

- [ ] **Step 1: Write `scripts/mcp_e2e.py` (full user story in one pass)**

```python
import bpy
s = bpy.context.scene
g = s.bpm_grid
# The exact workflow from the ground-truth video: 100 BPM visual standard,
# 30 fps, 64 beats, then a live tempo change to 128.
g.bpm, g.fps, g.beats, g.beats_per_bar = 100.0, 30, 64, 4
g.marker_density = "EVERY_BEAT"
bpy.ops.bpm_grid.generate()
r1 = (s.render.fps, s.frame_start, s.frame_end, len(s.timeline_markers))
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
r2 = (s.render.fps, s.frame_start, s.frame_end, len(s.timeline_markers))
print("PASS: e2e" if (r1 == (30, 1, 1152, 64) and r2 == (30, 1, 900, 64))
      else f"FAIL: e2e {r1} {r2}")
```

Run via MCP. Expected: `PASS: e2e`. Leave the 128-BPM grid in place for the screenshot.

- [ ] **Step 2: Screenshot the result**

Use `mcp__Blender__get_screenshot_of_window_as_image` (or the area variant aimed at the Timeline/Graph Editor). Confirm visually: markers named `1.1 … 16.4` across the timeline, frame range 1–900, Beat Grid panel visible in the sidebar. Send the screenshot to Bryan with SendUserFile if it is on disk, otherwise describe what was verified.

- [ ] **Step 3: Write `README.md`**

```markdown
# VJ Beat Grid

Blender add-on: BPM-synced scene setup for VJ loop assets. Enter BPM / fps /
beats — get a loop-exact frame range, DAW-named beat markers (`1.1 … 16.4`),
and one-click BPM-locked oscillators on any property.

Math per the "Framerate, BPM, and Duration for VJ assets" workflow:
`frames_per_beat = (60/BPM) × fps`; oscillator phase multiplier
`2π·(1/fps)·(bpm/60)`; loops are first-frame ≡ wrap-frame by construction.

## Install

1. `scripts/build_zip.sh` → `dist/vj_beat_grid.zip`
2. Blender ▸ Edit ▸ Preferences ▸ Add-ons ▸ Install… ▸ pick the zip ▸ enable
   **VJ Beat Grid** (category Animation). Blender 3.6+.

## Use

- Sidebar (N) ▸ **Beat Grid** tab in the 3D View or Graph Editor:
  set BPM / FPS / Beats / Beats-per-Bar → **Generate**.
- Right-click any animatable property → **Add BPM Oscillator**, or select
  F-Curves and use Graph Editor ▸ Channel ▸ Add BPM Oscillator.
- Re-running Generate after a BPM change re-syncs every oscillator in the file.
- The loop-inexact warning appears when `beats × frames-per-beat` is not a
  whole number — the one case where the clip will not loop seamlessly.

## Dev

- `python3 -m pytest tests/ -q` — pure-math tests, no Blender needed.
- `scripts/mcp_verify_*.py` — paste into the Blender MCP to verify live.
```

- [ ] **Step 4: Run the full pytest suite one final time**

Run: `python3 -m pytest tests/ -q`
Expected: 29 passed.

- [ ] **Step 5: Commit**

```bash
git add README.md scripts/mcp_e2e.py
git commit -m "feat: e2e verification script and README"
```

---

## Self-Review Notes (run after drafting — resolved)

- **Spec coverage:** formulas table → Tasks 1–3; PropertyGroup table → Task 4; Generate/Clear behaviors incl. re-sync + warning → Task 5; both oscillator entry points, grid-anchored phase, remove op, error reports → Task 6; live verification + screenshot → Tasks 4–7; README/out-of-scope untouched by code — OK.
- **Placeholder scan:** none — every step has concrete code/commands and expected outputs.
- **Type consistency:** `apply_oscillator_to_fcurve(fc, g, scene, midpoint)` matches its Task 6 verify usage; `parse_osc_name` returns float-or-None consistently; `beat_indices(..., bars_only: bool)` maps from the enum at the Task 5 call site.
- **Known adaptation points (not placeholders — decision rules):** Blender 5.x slotted actions (probe in Task 4 Step 2 decides), `UI_MT_button_context_menu` availability and `_draw_funcs` introspection (fallbacks specified in Task 6 Step 5).
