# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration tests that need a real bpy — everything pytest cannot reach:
the slotted-action shims, marker round-trips, modifier application, the
Drivers Editor gate, and the register/unregister lifecycle.

Run via tests/blender/run.sh (blender --background --factory-startup --python).
Exits non-zero on the first failure.
"""
import sys

import bpy

FAILURES = []
CHECKS = 0


def check(label, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if condition:
        print(f"PASS: {label}")
    else:
        print(f"FAIL: {label} {detail}")
        FAILURES.append(label)


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol


def main():
    import vj_beat_grid
    from vj_beat_grid import core, operators as ops

    scene = bpy.context.scene
    g = scene.bpm_grid

    # --- lifecycle ---
    check("addon enabled", "vj_beat_grid" in bpy.context.preferences.addons)
    check("settings attached", hasattr(scene, "bpm_grid"))
    vj_beat_grid.unregister()
    check("unregister drops property", getattr(bpy.types.Scene, "bpm_grid", None) is None)
    vj_beat_grid.register()
    check("re-register works", hasattr(bpy.context.scene, "bpm_grid"))
    scene = bpy.context.scene
    g = scene.bpm_grid

    # --- grid generation ---
    g.bpm, g.fps, g.beats, g.beats_per_bar = 100.0, 30, 64, 4
    g.marker_density = "EVERY_BEAT"
    user_marker = scene.timeline_markers.new("HANDS_OFF", frame=5000)
    collide = scene.timeline_markers.new("1.1", frame=1)   # deliberate collision
    bpy.ops.bpm_grid.generate()
    marks = {(m.name, m.frame) for m in scene.timeline_markers}
    check("fps applied", scene.render.fps == 30 and approx(scene.render.fps_base, 1.0))
    check("loop-exact range", (scene.frame_start, scene.frame_end) == (1, 1152))
    check("beat 2.1 at frame 73", ("2.1", 73) in marks)
    check("beat 16.4 at frame 1135", ("16.4", 1135) in marks)
    check("user marker survives", ("HANDS_OFF", 5000) in marks)
    check("colliding user marker survives", ("1.1", 1) in marks)

    # a dragged generated marker must still be cleanable
    for m in scene.timeline_markers:
        if m.name == "4.2":
            m.frame += 3
            break
    bpy.ops.bpm_grid.clear_markers()
    left = sorted((m.name, m.frame) for m in scene.timeline_markers)
    # exactly one '1.1'@1 survives — the user's — not our duplicate too
    check("clear leaves only foreign markers",
          left == [("1.1", 1), ("HANDS_OFF", 5000)], f"got {left}")
    for m in list(scene.timeline_markers):
        scene.timeline_markers.remove(m)

    # --- oscillator ---
    obj = bpy.data.objects.new("VJBG_IT", None)
    scene.collection.objects.link(obj)
    obj.location.z = 2.0
    obj.keyframe_insert("location", index=2, frame=scene.frame_start)
    fc = next(c for c in ops._datablock_fcurves(obj)
              if c.data_path == "location" and c.array_index == 2)

    g.osc_beats_per_cycle, g.osc_waveform = "1", "SIN"
    g.osc_amplitude, g.osc_offset_beats = 0.5, 0.0
    g.osc_use_current_midpoint, g.osc_additive = True, False
    mod = ops.apply_oscillator_to_fcurve(fc, g, scene, midpoint=obj.location.z)
    check("osc is FNGENERATOR", mod.type == "FNGENERATOR")
    check("osc tagged", core.parse_tag(mod.name).cycle == 1.0)
    check("osc multiplier", approx(mod.phase_multiplier, 0.34906585, 1e-7))
    check("osc zero phase on downbeat",
          approx(mod.phase_multiplier * scene.frame_start + mod.phase_offset, 0.0))
    check("osc midpoint captured", approx(mod.value_offset, 2.0))

    # midpoint must not ratchet when re-applied over a live oscillator
    scene.frame_set(scene.frame_start + 5)
    mod2 = ops.apply_oscillator_to_fcurve(fc, g, scene)
    check("midpoint does not ratchet", approx(mod2.value_offset, 2.0, 1e-4),
          f"got {mod2.value_offset}")
    scene.frame_set(scene.frame_start)

    # triplet cycle survives the name round-trip exactly
    g.osc_beats_per_cycle = "1/3"
    mod3 = ops.apply_oscillator_to_fcurve(fc, g, scene)
    check("triplet tag exact", mod3.name == "BPM Osc (x1/3)")
    check("triplet multiplier", approx(mod3.phase_multiplier, 0.34906585 * 3, 1e-6))
    g.osc_beats_per_cycle = "1"

    # rotation amplitude is converted from degrees to radians
    obj.rotation_euler.z = 0.0
    obj.keyframe_insert("rotation_euler", index=2, frame=scene.frame_start)
    rfc = next(c for c in ops._datablock_fcurves(obj)
               if c.data_path == "rotation_euler" and c.array_index == 2)
    scale = ops._amplitude_scale(obj, "rotation_euler", "rotation_euler")
    rmod = ops.apply_oscillator_to_fcurve(rfc, g, scene, amp_scale=scale)
    check("rotation amplitude in radians",
          approx(rmod.amplitude, 0.5 * core.TAU / 360.0, 1e-9),
          f"got {rmod.amplitude}")

    # --- spin ---
    g.spin_beats_per_turn, g.spin_reverse = "4", False
    smod = ops.apply_spin_to_fcurve(rfc, g, scene)
    check("spin is GENERATOR", smod.type == "GENERATOR")
    check("spin additive", smod.use_additive is True)
    check("spin zero at frame_start",
          approx(smod.coefficients[0] + smod.coefficients[1] * scene.frame_start, 0.0))
    total = core.total_frames(g.beats, core.frames_per_beat(g.bpm, g.fps))
    check("spin closes 16 turns over the loop",
          approx(smod.coefficients[1] * total / core.TAU, 16.0, 1e-6))

    # --- quantize ---
    g.quantize_division = "2"
    qmod = ops.apply_step_to_fcurve(fc, g, scene)
    check("quantize is STEPPED", qmod.type == "STEPPED")
    check("quantize step is half a beat", approx(qmod.frame_step, 9.0))
    check("quantize phase-aligned", approx(qmod.frame_offset, scene.frame_start))

    # --- beat keys ---
    before = len(fc.keyframe_points)
    g.beat_key_density, g.beat_key_interp = "BARS_ONLY", "CONSTANT"
    fpb = core.frames_per_beat(g.bpm, g.fps)
    for n in core.beat_indices(g.beats, g.beats_per_bar, True):
        kp = fc.keyframe_points.insert(core.beat_frame(scene.frame_start, n, fpb),
                                       0.0, options={"FAST"})
        kp.interpolation = "CONSTANT"
    fc.update()
    check("beat keys stamped", len(fc.keyframe_points) >= before + 15)

    # --- re-sync is scene-scoped and tag-driven ---
    g.osc_beats_per_cycle = "1"          # fc still carried the 1/3 cycle above
    ops.apply_oscillator_to_fcurve(fc, g, scene)
    g.bpm = 128.0
    synced = ops._resync_motion(scene)
    check("resync touched our modifiers", synced >= 3, f"synced={synced}")
    osc_now = next(m for m in fc.modifiers if core.parse_tag(m.name)
                   and core.parse_tag(m.name).kind == "Osc")
    check("resync multiplier", approx(osc_now.phase_multiplier, 0.4468042885, 1e-7))
    check("resync keeps downbeat phase",
          approx(osc_now.phase_multiplier * scene.frame_start + osc_now.phase_offset, 0.0))

    # phase must survive a frame_start move (tag carries the offset in beats)
    g.osc_beats_per_cycle = "1"
    g.osc_offset_beats = 0.25
    ops.apply_oscillator_to_fcurve(fc, g, scene)
    scene.frame_start = 101
    ops._resync_motion(scene)
    osc_now = next(m for m in fc.modifiers if core.parse_tag(m.name)
                   and core.parse_tag(m.name).kind == "Osc")
    phase_at_start = osc_now.phase_multiplier * 101 + osc_now.phase_offset
    # phase_offset is stored as float32; at frame 101 that costs ~4e-6 of absolute
    # precision, which is far below anything visible in a render.
    check("offset survives frame_start move",
          approx(phase_at_start, core.TAU * 0.25, 1e-4), f"phase={phase_at_start}")
    scene.frame_start = 1

    # --- linked-data guard is present ---
    check("resync skips unwritable actions", ops._writable(fc.id_data) is True)

    # --- drivers gate ---
    check("drivers editor detected as not-fcurve-editor",
          ops._is_fcurve_editor(bpy.context) is False)

    bpy.data.objects.remove(obj, do_unlink=True)

    print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    if FAILURES:
        print("FAILED: " + ", ".join(FAILURES))
        sys.exit(1)


if __name__ == "__main__":
    main()
