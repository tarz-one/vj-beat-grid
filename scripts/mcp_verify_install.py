"""Paste into mcp__Blender__execute_blender_code — verifies skeleton install."""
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
