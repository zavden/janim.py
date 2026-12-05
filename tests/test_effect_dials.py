"""Dials that mean nothing cost nothing, a master dial is a master dial, and a typo fails early.

* `VHS.intensity` scales `chroma_bleed` like every other part of the tape: up to
  ef2c00b the colour smear came in at full strength at intensity 0.01. The default
  `chroma_bleed` is 0.30, so a default `VHS()` (intensity 0.5) still smears ef2c00b's 0.15.
* An effect whose dials are at identity skips its pass when skipping leaves the
  frame identical: `RadialBlur(0)` (its 32 samples of one texel sum exactly: the
  texture is float16), a `VHS` or a `CRT` with every sub-dial at zero, and
  `Bloom(intensity=0)` keeps only its saturating sum `min(layer, 1)` — the one
  thing its pyramid did to the picture — as a single pass instead of thirteen.
  `BoxBlur(0)` is NOT an identity (it blurs one pixel) and still runs.
* `Layer(blend=...)` refuses an unknown blend mode when it is built, with the list
  of modes; up to ef2c00b the error came at the first frame.

Measured on radv at 640×360 (2026-11-30).
"""

import sys

import numpy as np

from janim import (
    CRT,
    VHS,
    Bloom,
    BoxBlur,
    Camera,
    Circle,
    Composition,
    Layer,
    RadialBlur,
    Rectangle,
    Square,
    Text,
    VGroup,
)
from janim.backend import render_composition, setup_compositor, setup_render_vm
from janim.core.compositor_types import BLEND_MODES

W, H = 640, 360
FW = 8.0 * 16 / 9


def _content():
    """Colour bars, a translucent disc and text: alpha above 1 at fill edges, partial coverage, colour."""
    bars = VGroup(*[
        Rectangle(width=0.9, height=5.0).set_fill(color, 1).set_stroke(width=0).move_to((-4.5 + 0.9 * k, 0, 0))
        for k, color in enumerate(("#FF3D8B", "#FFD25E", "#39D0FF", "#7FDD58", "#FFFFFF", "#8A5CF6", "#F0A045", "#222222"))
    ])
    disc = Circle(radius=1.4).set_fill("#58C4DD", 0.6).set_stroke("#FFFFFF", width=4).move_to((3.2, 0.5, 0))
    label = Text("identity", size=0.6).move_to((3.2, -2.5, 0))
    return [bars, disc, label]


def _frame_and_passes(effects):
    """Top-down RGB of the content with `effects`, and the passes the effects cost."""
    camera = Camera(width=W, height=H)
    with setup_render_vm(W, H) as rv, setup_compositor(rv) as cg:
        comp = Composition(Layer(*_content()), background=(0.02, 0.03, 0.05, 1))
        render_composition(comp, camera, rv=rv, cg=cg, flip_y=True)
        before = cg.quads
        render_composition(comp, camera, rv=rv, cg=cg, flip_y=True)
        plain = cg.quads - before
        comp = Composition(Layer(*_content(), effects=list(effects)), background=(0.02, 0.03, 0.05, 1))
        before = cg.quads
        pixels = render_composition(comp, camera, rv=rv, cg=cg, flip_y=True)
        return pixels, cg.quads - before - plain


def test_radial_blur_at_zero_is_skipped():
    plain, _ = _frame_and_passes([])
    pixels, passes = _frame_and_passes([RadialBlur(0.0, center_point=(1.0, -2.0))])
    assert passes == 0, passes
    assert np.array_equal(pixels, plain)


def test_bloom_at_zero_intensity_is_one_saturating_pass():
    """Bloom(intensity=0) used to run its pyramid only to add zero; what it did to the picture was
    min(layer, 1). The same frame comes out of a Bloom whose halo is scaled to nothing."""
    pixels, passes = _frame_and_passes([Bloom(threshold=0.2, intensity=0.0, sigma=0.3)])
    full, _ = _frame_and_passes([Bloom(threshold=0.2, intensity=1e-30, sigma=0.3)])
    assert passes == 1, passes
    assert np.array_equal(pixels, full)


def test_vhs_and_crt_with_every_dial_at_zero_are_skipped():
    plain, _ = _frame_and_passes([])
    vhs = VHS(intensity=1.0, chroma_bleed=0.0, jitter=0.0, noise=0.0, head_switch=0.0)
    crt = CRT(intensity=1.0, scan_depth=0.0, mask=0.0, curvature=0.0, vignette=0.0, roll=0.0)
    for effect in (vhs, crt):
        pixels, passes = _frame_and_passes([effect])
        assert passes == 0, (effect, passes)
        assert np.array_equal(pixels, plain), effect


def test_box_blur_at_zero_still_blurs_one_pixel():
    plain, _ = _frame_and_passes([])
    pixels, passes = _frame_and_passes([BoxBlur(0.0)])
    assert passes == 2 and not np.array_equal(pixels, plain), passes


def test_vhs_chroma_bleed_follows_intensity():
    """Only the smear acting: VHS(intensity=k, chroma_bleed=c) is VHS(intensity=1, chroma_bleed=k·c)
    to the bit, and at intensity 0.001 the smear is gone."""
    def vhs(intensity, chroma):
        return VHS(intensity=intensity, chroma_bleed=chroma, jitter=0.0, noise=0.0, head_switch=0.0)

    half, _ = _frame_and_passes([vhs(0.5, 0.3)])
    full, _ = _frame_and_passes([vhs(1.0, 0.15)])
    assert np.array_equal(half, full)
    plain, _ = _frame_and_passes([])
    faint, _ = _frame_and_passes([vhs(0.001, 0.3)])
    strong, _ = _frame_and_passes([vhs(1.0, 0.3)])
    assert np.abs(faint.astype(int) - plain).max() <= 1
    assert np.abs(strong.astype(int) - plain).max() > 40


def test_default_vhs_smears_as_before_the_master_dial():
    """A default VHS() (intensity 0.5) smears 0.15 scene units, ef2c00b's default smear: its
    chroma_bleed is 0.30, so chroma_bleed · intensity is the old 0.15. Only the smear acting, the
    default VHS is VHS(intensity=1, chroma_bleed=0.15) to the bit (×0.5 and ×1 are exact in f32),
    and it does smear."""
    default = VHS()
    assert (default.intensity, default.chroma_bleed) == (0.5, 0.30), default
    assert default.chroma_bleed * default.intensity == 0.15
    smear_only = {"jitter": 0.0, "noise": 0.0, "head_switch": 0.0}
    pixels, _ = _frame_and_passes([VHS(**smear_only)])
    before, _ = _frame_and_passes([VHS(intensity=1.0, chroma_bleed=0.15, **smear_only)])
    assert np.array_equal(pixels, before)
    plain, _ = _frame_and_passes([])
    assert np.abs(pixels.astype(int) - plain).max() > 40


def test_unknown_blend_mode_fails_when_the_layer_is_built():
    for blend in ("lighten", "Add", None, ["add"]):
        try:
            Layer(Square(), blend=blend)
        except ValueError as error:
            assert all(mode in str(error) for mode in BLEND_MODES), str(error)
        else:
            raise AssertionError(f"blend={blend!r} was accepted")
    for blend in BLEND_MODES:
        assert Layer(Square(), blend=blend).blend == blend
    try:
        Layer(effects=[], blend="add")                      # an adjustment layer keeps its own message
    except ValueError as error:
        assert "adjustment layer" in str(error), str(error)
    else:
        raise AssertionError("an adjustment layer accepted blend='add'")


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK   {name}")
            except Exception as error:  # noqa: BLE001 — the report names every failure
                failures += 1
                print(f"BAD  {name}: {type(error).__name__}: {str(error)[:300]}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
