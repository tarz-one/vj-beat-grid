# VJ Beat Grid

**BPM-synced scene setup and beat-locked procedural motion for Blender 3.6 – 5.x.**

Enter **BPM**, **FPS**, and **Beats** in the sidebar — get a loop-exact frame range, DAW-style `bar.beat` timeline markers (`1.1 … 16.4`), and 1-click beat-locked oscillators, continuous spins, cascades, and stepped quantizers on any animatable property.

Clips rendered with **VJ Beat Grid** loop without seam drift (`first_frame ≡ wrap_frame` by construction) and lock immediately under BPM-sync or tempo-tap in **Resolume**, **TouchDesigner**, **VDMX**, or **MadMapper**.

---

## Install

### Option A — Download Release Zip (Recommended)
1. Download **`vj_beat_grid.zip`** from the [Latest Release](https://github.com/tarz-one/vj-beat-grid/releases/latest) (or build locally with `./scripts/build_zip.sh` -> `dist/vj_beat_grid.zip`).
2. **Blender 4.2+ / 5.x (Extension):** `Edit ▸ Preferences ▸ Get Extensions ▸ ⌄ (top-right) ▸ Install from Disk…` -> select `vj_beat_grid.zip` (or drag-and-drop the zip onto Blender).
3. **Blender 3.6 – 4.1 (Add-on):** `Edit ▸ Preferences ▸ Add-ons ▸ Install…` -> select `vj_beat_grid.zip` -> enable **VJ Beat Grid** (*Animation*).

---

## Quick Start & Tools

Open **Sidebar (`N`) ▸ Beat Grid** in either the **3D Viewport** or the **Graph Editor**.

### 1. Grid Setup
Set **BPM / FPS / Beats / Beats-per-Bar** -> click **Generate**.
- Sets scene FPS, loop-exact frame range (`start … start + total - 1`), and tracked `bar.beat` markers (preserving any hand-placed markers).
- Readout displays total frames, duration in seconds, bar count, and **DJ playback percentage** at any target live tempo (e.g. a `100 BPM` clip played in a `128 BPM` set runs at `128.0%`).
- Live guards flag fractional frame totals, mid-bar loop endings, non-`1.0` `fps_base` (`29.97` / `23.976`), or `frame_step != 1`.

### 2. Beat-Locked Motion
Right-click **any animatable property** in Blender, or use **Channel ▸ Beat Grid** on selected F-Curves in the Graph Editor:

| Operator | What It Does |
|---|---|
| **Add BPM Oscillator** | Attaches a phase-locked Built-in Function modifier (`SIN`, `COS`, etc.) anchored to the downbeat. Supports straight, **triplet** (`1/3`, `2/3`, `4/3`), and **dotted** (`3/8`, `3/4`, `3/2`) cycle ratios, plus additive layering over existing keyframes. |
| **Add BPM Spin** | Attaches an additive linear Generator modifier — a continuous, never-reversing `360°` turn every `N` beats. |
| **Cascade** | Applies the BPM oscillator across multiple selected objects with a per-object phase offset (ordered by selection, name, world X/Y, or distance from active). |
| **Stamp Keys on Beats** | Inserts keyframes on every beat or bar (`CONSTANT` by default for hard on-beat cuts). |
| **Quantize to Beat** | Adds a downbeat-aligned Stepped F-Curve modifier so smooth curves snap cleanly to rhythmic subdivisions. |
| **Half-Time / Double-Time** | Retimes existing BPM motion in place while preserving amplitude, midpoint, and downbeat phase. |

### 3. Output Setup
Configures RGBA/alpha output, resets frame steps that would drop beats, and stamps self-describing output filenames (`clip_100bpm_64beats_30fps_####`).

---

## The Math: Two Independent Loop Conditions

A VJ clip only loops seamlessly when **both** conditions hold:

1. **Frame range tiles:** `beats × frames_per_beat` is an integer, where `frames_per_beat = (60 / BPM) × FPS`.
   *(Fractional `frames_per_beat` is fine as long as the product is whole — e.g. `128 BPM @ 30 FPS = 14.0625 fpb`, and `64 × 14.0625 = 900` exact frames!)*
2. **Every motion closes a whole cycle:** `beats / beats_per_cycle` is an integer.
   *(This depends on neither FPS nor BPM — a quarter-cycle remainder snaps a full amplitude at the loop seam; a half-cycle cosine remainder snaps peak-to-trough by `2×` amplitude.)*

Both panels verify these two invariants independently, quantify any seam jump, and suggest the nearest beat counts that close cleanly.

| Quantity | Formula | Example (`100 BPM`, `30 FPS`, `64 beats`) |
|---|---|---|
| Frames per beat (`fpb`) | `(60 / bpm) × fps` | `18.0` |
| Total loop frames | `round(beats × fpb)` | `1152` (`1 … 1152`, wrap frame `1153 ≡ 1`) |
| Beat `n` marker frame | `frame_start + round(n × fpb)` | Beat `4` (`2.1`) -> frame `73` (zero cumulative drift) |
| Oscillator phase multiplier (`m`) | `2π × (1 / fps) × (bpm / 60) ÷ beats_per_cycle` | `1`-beat cycle -> `2π / 18 ≈ 0.3490659` |
| Oscillator phase offset | `2π × (offset_beats ÷ beats_per_cycle) - m × frame_start` | Hits `0` radians on `frame_start` regardless of start offset |

---

## Development & Verification

- **Pure-math test suite (`90` tests, no Blender required):**
  ```bash
  python3 -m pytest tests/test_core.py -q
  ```
- **Headless Blender integration suite (`34` checks in an isolated temp user-scripts dir):**
  ```bash
  ./tests/blender/run.sh [/path/to/Blender]
  ```
  Verified across **Blender 3.6 LTS** and **Blender 5.x** (includes compatibility shims for Blender 5.x slotted Actions `strip.channelbag(slot).fcurves` alongside legacy `Action.fcurves`).

---

## License

[GPL-3.0-or-later](LICENSE) — required for Blender `bpy` add-ons and compatible with [extensions.blender.org](https://extensions.blender.org/).
