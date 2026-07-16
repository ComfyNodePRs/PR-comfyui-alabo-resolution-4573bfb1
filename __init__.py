"""comfyui-alabo-resolution.

AlaboResolutionPreset: one control that emits render width, height, and
frame count from an aspect-ratio dropdown, a scale multiplier, and a
duration in real seconds.

    aspect   -> 16:9, 9:16, 1.37:1, 2.35:1, 1:1, 4:5, 21:9
    scale    -> 0.25x .. 2x around an SD1.5-friendly base short edge
    seconds  -> real clip length; frames = round(seconds * fps / rife_mult)

Outputs wire into EmptyLatentImage (width, height), IPAdapterWeights
(frames), and VHS_VideoCombine (fps). Render low, upscale last.
"""

from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
