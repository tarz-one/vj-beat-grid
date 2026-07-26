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

from . import operators, ui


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


_CLASSES = (VJBGSettings,) + operators.CLASSES + ui.CLASSES


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bpm_grid = bpy.props.PointerProperty(type=VJBGSettings)


def unregister():
    del bpy.types.Scene.bpm_grid
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
