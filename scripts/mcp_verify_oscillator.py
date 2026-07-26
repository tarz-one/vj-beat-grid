"""Paste into mcp__Blender__execute_blender_code — verifies oscillator ops."""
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
fc = next(c for c in vops._datablock_fcurves(obj)
          if c.data_path == "location" and c.array_index == 2)

mod = vops.apply_oscillator_to_fcurve(fc, g, s, midpoint=obj.location.z)
waveform = getattr(mod, "function_type", None) or getattr(mod, "function", None)
checks = [
    ("type", mod.type == "FNGENERATOR"),
    ("name tag", vcore.parse_osc_name(mod.name) == 1.0),
    ("function", waveform == "SIN"),
    ("amplitude", abs(mod.amplitude - 0.5) < 1e-9),
    ("midpoint", abs(mod.value_offset - 2.0) < 1e-9),
    ("multiplier", abs(mod.phase_multiplier - 0.34906585) < 1e-7),
    ("downbeat phase 0", abs(mod.phase_multiplier * s.frame_start + mod.phase_offset) < 1e-9),
]
# re-sync on BPM change via Generate
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
checks += [
    ("resynced multiplier", abs(mod.phase_multiplier - 0.4468042885) < 1e-7),
    ("resynced downbeat phase 0", abs(mod.phase_multiplier * s.frame_start + mod.phase_offset) < 1e-6),
]
removed = vops.remove_oscillators_from_fcurve(fc)
checks += [("removed", removed == 1 and not any(
    vcore.parse_osc_name(m.name) for m in fc.modifiers))]
checks += [
    ("button menu appended", any(getattr(f, "__name__", "") == "menu_button_context"
        for f in bpy.types.UI_MT_button_context_menu.draw._draw_funcs)),
    ("graph menu appended", any(getattr(f, "__name__", "") == "menu_graph_channel"
        for f in bpy.types.GRAPH_MT_channel.draw._draw_funcs)),
]
print("\n".join(f"{'PASS' if v else 'FAIL'}: {k}" for k, v in checks))
# cleanup
bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.bpm_grid.clear_markers()
