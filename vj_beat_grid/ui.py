# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from . import core


def _warn(layout, text, icon="ERROR"):
    sub = layout.column()
    sub.alert = True
    sub.label(text=text, icon=icon)


def _draw_grid(layout, context, g):
    col = layout.column(align=True)
    col.prop(g, "bpm")
    col.prop(g, "fps")
    col.prop(g, "beats")
    col.prop(g, "beats_per_bar")
    layout.prop(g, "marker_density", text="Markers")

    fpb = core.frames_per_beat(g.bpm, g.fps)
    total = core.total_frames(g.beats, fpb)
    info = layout.column(align=True)
    info.label(text=f"{fpb:.4g} f/beat · {total} frames · "
                    f"{core.clip_seconds(total, g.fps):.2f} s")
    info.label(text=f"{core.bars_in_loop(g.beats, g.beats_per_bar):g} bars @ "
                    f"{g.beats_per_bar}/4")

    if not core.is_loop_exact(g.beats, fpb):
        _warn(layout, f"Loop inexact: {g.beats * fpb:.3f} frames")
    if not core.is_bar_aligned(g.beats, g.beats_per_bar):
        _warn(layout, f"Ends mid-bar: {core.bars_in_loop(g.beats, g.beats_per_bar):.2f} bars",
              icon="INFO")
    scene_fps = context.scene.render.fps / max(context.scene.render.fps_base, 1e-6)
    if abs(scene_fps - g.fps) > 0.01:
        _warn(layout, f"Scene is {scene_fps:g} fps — press Generate", icon="INFO")

    row = layout.row(align=True)
    row.operator("bpm_grid.generate", text="Generate", icon="TIME")
    row.operator("bpm_grid.clear_markers", text="Clear", icon="X")

    tempo = layout.column(align=True)
    tempo.prop(g, "dj_bpm")
    tempo.label(text=f"→ play at {core.playback_percent(g.dj_bpm, g.bpm):.1f}% "
                     f"(Resolume BPM-sync)")


def _hint(layout, what):
    """The motion operators need a target, so they only enable from a property
    right-click or a Graph Editor selection. Say so rather than showing a
    button that can never be pressed here."""
    col = layout.column(align=True)
    col.label(text=f"Right-click a property ▸", icon="INFO")
    col.label(text=what)


def _draw_osc(layout, g, in_graph):
    col = layout.column(align=True)
    col.prop(g, "osc_beats_per_cycle")
    col.prop(g, "osc_waveform", text="Phase")
    col.prop(g, "osc_amplitude")
    col.prop(g, "osc_offset_beats")
    col = layout.column(align=True)
    col.use_property_split = False
    col.prop(g, "osc_use_current_midpoint")
    col.prop(g, "osc_additive")

    cycle = core.parse_ratio(g.osc_beats_per_cycle)
    cycles = core.cycles_in_loop(g.beats, cycle)
    if core.is_osc_loop_exact(g.beats, cycle):
        layout.label(text=f"{cycles:g} cycles over the loop", icon="CHECKMARK")
    else:
        lo, hi = core.suggest_loop_exact_beats(g.beats, cycle)
        _warn(layout, f"{cycles:.2f} cycles — jumps at the seam")
        _warn(layout, f"use {lo} or {hi} beats", icon="BLANK1")

    if in_graph:
        layout.operator("bpm_grid.add_oscillator", icon="FCURVE")
        layout.operator("bpm_grid.remove_oscillator", icon="X")
    else:
        _hint(layout, "Add BPM Oscillator")
    # Retiming scans the scene, so it works from either sidebar.
    row = layout.row(align=True)
    row.operator("bpm_grid.scale_oscillator", text="Half-Time").factor = 2.0
    row.operator("bpm_grid.scale_oscillator", text="Double-Time").factor = 0.5


def _draw_motion(layout, g, in_graph):
    spin = layout.column(align=True)
    spin.prop(g, "spin_beats_per_turn")
    spin.prop(g, "spin_offset_beats")
    sub = spin.column(align=True)
    sub.use_property_split = False
    sub.prop(g, "spin_reverse")
    turns = core.cycles_in_loop(g.beats, core.parse_ratio(g.spin_beats_per_turn))
    if core.is_osc_loop_exact(g.beats, core.parse_ratio(g.spin_beats_per_turn)):
        layout.label(text=f"{turns:g} turns over the loop", icon="CHECKMARK")
    else:
        _warn(layout, f"{turns:.2f} turns — jumps at the seam")
    if in_graph:
        layout.operator("bpm_grid.add_spin", icon="FILE_REFRESH")
    else:
        _hint(layout, "Add BPM Spin")

    layout.separator()
    keys = layout.column(align=True)
    keys.prop(g, "beat_key_density")
    keys.prop(g, "beat_key_interp")
    if in_graph:
        layout.operator("bpm_grid.stamp_beat_keys", icon="KEYFRAME_HLT")
        layout.prop(g, "quantize_division")
        layout.operator("bpm_grid.quantize_to_beat", icon="IPO_CONSTANT")
    else:
        _hint(layout, "Stamp Keys on Beats")
        layout.prop(g, "quantize_division")

    layout.separator()
    casc = layout.column(align=True)
    casc.prop(g, "cascade_spread_beats")
    casc.prop(g, "cascade_order")
    row = casc.column(align=True)
    row.use_property_split = False
    row.prop(g, "cascade_ring")
    row.prop(g, "cascade_reverse")
    if in_graph:
        layout.operator("bpm_grid.cascade_oscillator", icon="MOD_ARRAY")
    else:
        _hint(layout, "Cascade BPM Oscillator")


def _draw_output(layout, context, g):
    col = layout.column(align=True)
    col.prop(g, "clip_name")
    col.prop(g, "delivery_format")
    if g.delivery_format == "PNG":
        sub = col.column(align=True)
        sub.use_property_split = False
        sub.prop(g, "delivery_alpha")

    stem = g.clip_name or bpy.path.display_name_from_filepath(bpy.data.filepath)
    layout.label(text=core.clip_basename(stem, g.bpm, g.fps, g.beats) + "_####")
    if context.scene.frame_step != 1:
        _warn(layout, f"Frame step is {context.scene.frame_step} — beats will be dropped")
    layout.operator("bpm_grid.setup_output", icon="OUTPUT")


class _PanelBase:
    bl_region_type = "UI"
    bl_category = "Beat Grid"

    def draw(self, context):
        self.layout.use_property_split = True
        self.layout.use_property_decorate = False


def _make_panels(space, suffix):
    """Parent + collapsible children for one editor.

    Real sibling Panel classes with bl_parent_id rather than layout.panel(),
    which only exists from 4.1 and would break the 3.6 floor in bl_info.
    """
    parent_id = f"VJBG_PT_grid_{suffix}"

    def draw_parent(self, context):
        _PanelBase.draw(self, context)
        _draw_grid(self.layout, context, context.scene.bpm_grid)

    in_graph = space == "GRAPH_EDITOR"

    def draw_osc(self, context):
        _PanelBase.draw(self, context)
        _draw_osc(self.layout, context.scene.bpm_grid, in_graph)

    def draw_motion(self, context):
        _PanelBase.draw(self, context)
        _draw_motion(self.layout, context.scene.bpm_grid, in_graph)

    def draw_output(self, context):
        _PanelBase.draw(self, context)
        _draw_output(self.layout, context, context.scene.bpm_grid)

    parent = type(parent_id, (_PanelBase, bpy.types.Panel), {
        "bl_idname": parent_id, "bl_label": "VJ Beat Grid",
        "bl_space_type": space, "draw": draw_parent})

    children = []
    for key, label, fn, closed in (
            ("osc", "Oscillator", draw_osc, False),
            ("motion", "Spin · Keys · Cascade", draw_motion, True),
            ("output", "Output", draw_output, True)):
        cls_id = f"VJBG_PT_{key}_{suffix}"
        children.append(type(cls_id, (_PanelBase, bpy.types.Panel), {
            "bl_idname": cls_id, "bl_label": label, "bl_space_type": space,
            "bl_parent_id": parent_id, "draw": fn,
            "bl_options": {"DEFAULT_CLOSED"} if closed else set()}))
    return (parent, *children)


CLASSES = _make_panels("VIEW_3D", "view3d") + _make_panels("GRAPH_EDITOR", "graph")
