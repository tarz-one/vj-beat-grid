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
