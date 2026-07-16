"""Alabo resolution + duration preset.

One dropdown for aspect, one for scale, one field for real seconds.
Emits width / height / frames / fps so a single node drives the empty
latent, the IPAdapter frame count, and the video frame rate.

Doctrine: SD1.5 + AnimateDiff render best near the training resolution
(~512 short edge). Render low here, then upscale as a separate final
pass. Do not push native resolution to 1024; SD1.5 repeats features and
OOMs on a 16GB card above ~640 short edge.
"""

from typing import Dict, Tuple


# aspect name -> (ratio_w, ratio_h)
ASPECTS: Dict[str, Tuple[int, int]] = {
    "16:9 landscape":  (16, 9),
    "9:16 portrait":   (9, 16),
    "3:4 portrait":    (3, 4),
    "4:3 landscape":   (4, 3),
    "1.37:1 Academy":  (137, 100),
    "2.35:1 scope":    (235, 100),
    "1:1 square":      (1, 1),
    "4:5 portrait":    (4, 5),
    "21:9 ultrawide":  (21, 9),
}

# scale label -> multiplier on the base short edge
SCALES: Dict[str, float] = {
    "0.25x": 0.25,
    "0.5x":  0.5,
    "0.75x": 0.75,
    "1x":    1.0,
    "1.5x":  1.5,
    "2x":    2.0,
}


def _round_to(value: float, multiple: int = 16) -> int:
    r = int(round(value / multiple)) * multiple
    return max(multiple, r)


class AlaboResolutionPreset:
    """Aspect + scale + seconds -> width, height, frames, fps.

    Wire (right-click > Convert Widget to Input on each target first):
        width  -> EmptyLatentImage.width
        height -> EmptyLatentImage.height
        frames -> IPAdapterWeights.frames
        fps    -> VHS_VideoCombine.frame_rate

    base_short_edge is the SD1.5 sweet spot (512). scale multiplies it.
    The short edge follows the orientation: portrait sizes the width,
    landscape sizes the height, square sizes both. All dims snap to a
    multiple of 16.

    frames is the LATENT frame count before interpolation:
        frames = round(seconds * fps / rife_multiplier)
    so the final clip is `seconds` long once RIFE multiplies the frames
    back up and VHS plays them at fps.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "aspect": (list(ASPECTS.keys()), {"default": "9:16 portrait"}),
                "scale": (list(SCALES.keys()), {"default": "1x"}),
                "seconds": ("FLOAT", {
                    "default": 4.0, "min": 0.5, "max": 60.0, "step": 0.5,
                    "tooltip": "Real clip length in seconds. Drives the frame count.",
                }),
                "base_short_edge": ("INT", {
                    "default": 512, "min": 256, "max": 1024, "step": 64,
                    "tooltip": "SD1.5 sweet spot is 512. Keep low; upscale last.",
                }),
                "fps": ("FLOAT", {
                    "default": 24.0, "min": 1.0, "max": 60.0, "step": 1.0,
                    "tooltip": "Playback frame rate. Wire into VHS_VideoCombine.frame_rate.",
                }),
                "rife_multiplier": ("INT", {
                    "default": 2, "min": 1, "max": 8, "step": 1,
                    "tooltip": "RIFE VFI multiplier. Must match the RIFE node so seconds stay honest.",
                }),
            },
        }

    RETURN_TYPES = ("INT", "INT", "INT", "FLOAT", "STRING")
    RETURN_NAMES = ("width", "height", "frames", "fps", "notes")
    FUNCTION = "resolve"
    CATEGORY = "alabo/resolution"
    DESCRIPTION = (
        "Aspect + scale + seconds preset. Emits width, height, latent "
        "frame count, and fps from one control. Render low, upscale last."
    )

    def resolve(
        self,
        aspect: str,
        scale: str,
        seconds: float = 4.0,
        base_short_edge: int = 512,
        fps: float = 24.0,
        rife_multiplier: int = 2,
    ):
        rw, rh = ASPECTS[aspect]
        mult = SCALES[scale]
        short = base_short_edge * mult

        if rw > rh:                       # landscape: height is the short edge
            height = _round_to(short)
            width = _round_to(short * rw / rh)
        elif rh > rw:                     # portrait: width is the short edge
            width = _round_to(short)
            height = _round_to(short * rh / rw)
        else:                             # square
            width = height = _round_to(short)

        rife_multiplier = max(1, int(rife_multiplier))
        frames = max(1, int(round(seconds * fps / rife_multiplier)))
        out_frames = frames * rife_multiplier
        actual_seconds = out_frames / fps if fps else 0.0

        notes = (
            f"[{aspect} @ {scale}]  {width}x{height}  ({rw}:{rh})\n"
            f"seconds={seconds:.1f} -> {frames} latent frames "
            f"x RIFE {rife_multiplier} = {out_frames} frames @ {fps:.0f}fps "
            f"= {actual_seconds:.2f}s\n"
            f"render low here, upscale last (SD1.5 sweet spot ~{base_short_edge})"
        )

        return (width, height, frames, float(fps), notes)


class AlaboQualityPreset:
    """One dropdown: draft or high. Emits width, height, steps together.

    Doctrine: scout at draft (half res, ~40% steps) across many seeds to
    find the composition/pose/lighting you like, then flip this one node
    to "high" and re-render only the winning seeds at full quality. Never
    iterate at full resolution.

    Wire (Convert Widget to Input on each target first):
        width  -> EmptyLatentImage.width / EmptySD3LatentImage.width / EmptyFlux2LatentImage.width
        height -> ...height (same nodes)
        steps  -> KSampler.steps / Flux2Scheduler.steps

    base_steps should match the model's own proven step count (30 for
    Z-Image Base, 20 for Flux.2 Klein distilled) so draft scales off the
    real recipe, not a guess.
    """

    PRESETS: Dict[str, Tuple[int, int]] = {
        "portrait (1024x1344)": (1024, 1344),
        "landscape (1344x1024)": (1344, 1024),
        "square (1024x1024)": (1024, 1024),
    }

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "quality": (["draft", "high"], {
                    "default": "draft",
                    "tooltip": "draft = fast scout (half res, ~40% steps). high = full render quality.",
                }),
                "orientation": (list(cls.PRESETS.keys()), {"default": "portrait (1024x1344)"}),
                "base_steps": ("INT", {
                    "default": 30, "min": 4, "max": 100, "step": 1,
                    "tooltip": "The model's proven full-quality step count (30 Z-Image Base, 20 Flux.2 Klein).",
                }),
                "draft_scale": ("FLOAT", {
                    "default": 0.5, "min": 0.15, "max": 1.0, "step": 0.05,
                    "tooltip": "Draft resolution as a fraction of the full preset.",
                }),
                "draft_step_fraction": ("FLOAT", {
                    "default": 0.4, "min": 0.1, "max": 1.0, "step": 0.05,
                    "tooltip": "Draft steps as a fraction of base_steps (floored at 8).",
                }),
            },
        }

    RETURN_TYPES = ("INT", "INT", "INT", "STRING")
    RETURN_NAMES = ("width", "height", "steps", "notes")
    FUNCTION = "resolve"
    CATEGORY = "alabo/resolution"
    DESCRIPTION = (
        "One draft/high toggle that drives width, height, and steps together. "
        "Scout cheap, promote winners to full quality. Never iterate at full res."
    )

    def resolve(
        self,
        quality: str,
        orientation: str,
        base_steps: int = 30,
        draft_scale: float = 0.5,
        draft_step_fraction: float = 0.4,
    ):
        base_w, base_h = self.PRESETS[orientation]

        if quality == "draft":
            width = _round_to(base_w * draft_scale)
            height = _round_to(base_h * draft_scale)
            steps = max(8, int(round(base_steps * draft_step_fraction)))
        else:
            width, height = base_w, base_h
            steps = base_steps

        notes = (
            f"[{quality}] {orientation} -> {width}x{height} @ {steps} steps\n"
            f"(full quality: {base_w}x{base_h} @ {base_steps} steps)"
        )

        return (width, height, steps, notes)


NODE_CLASS_MAPPINGS = {
    "AlaboResolutionPreset": AlaboResolutionPreset,
    "AlaboQualityPreset": AlaboQualityPreset,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AlaboResolutionPreset": "Alabo Resolution Preset",
    "AlaboQualityPreset": "Alabo Quality Preset (draft/high)",
}
