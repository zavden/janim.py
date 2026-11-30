"""A track matte is the next layer's whole picture: effects, mask and precomp included.

Run it directly (`python tests/test_track_matte.py`) or with pytest (GPU).

`Layer(content, matte="alpha")` consumes the next layer as coverage. It used to
render only that layer's raw mobjects: its effects and mask were skipped (a
blurred matte cut with a hard edge) and a precomp as matte raised
`TypeError: 'Composition' object is not iterable` at the first frame, although
the tutorial (c3_01/06) gives exactly that as the reason a matte exists. The
matte layer now goes through the same path as any layer (content or precomp,
effects, window, mask); only its opacity and blend are not used.

The references are built with what already worked: a blurred matte equals a
`Mask` with the same `feather` (both blur the cutter's coverage with the same
pass), and a matte cut by its own mask equals the cutter cropped beforehand.
"""
import sys

import numpy as np

from janim import Blur, Camera, Circle, Composition, Layer, Mask, Rectangle
from janim.backend import render_composition, setup_compositor, setup_render_vm


CAMERA = Camera(width=256, height=144)


def _render(*layers):
    with setup_render_vm(CAMERA.width, CAMERA.height) as rv, setup_compositor(rv) as cg:
        try:
            return render_composition(Composition(*layers, background=(0, 0, 0, 1)), CAMERA, rv=rv, cg=cg).astype(int)
        except TypeError as error:
            raise AssertionError(f"{type(error).__name__}: {error}") from error


def _band():
    return Rectangle(width=10, height=6).set_fill("#FFD25E", 1).set_stroke(width=0)


def _disc():
    return Circle(radius=1.5).set_fill("#FFFFFF", 1).set_stroke(width=0)


def _soft(image):
    row = image[CAMERA.height // 2, :, 0]
    return int(np.count_nonzero((row > 8) & (row < 247)))


def test_plain_matte_cuts_with_a_hard_edge():
    image = _render(Layer(_band(), matte="alpha"), Layer(_disc()))
    assert image[72, 128, 0] == 255 and image[72, 5, 0] == 0
    assert _soft(image) <= 4, _soft(image)


def test_matte_layer_effects_are_applied():
    image = _render(Layer(_band(), matte="alpha"), Layer(_disc(), effects=[Blur(0.3)]))
    reference = _render(Layer(_band(), mask=Mask(_disc(), feather=0.3)))
    assert _soft(reference) > 20, _soft(reference)
    assert _soft(image) > 20, f"a blurred matte cut with a hard edge ({_soft(image)} soft pixels)"
    assert np.abs(image - reference).max() <= 1, np.abs(image - reference).max()


def test_precomp_matte():
    image = _render(Layer(_band(), matte="alpha"), Layer(Composition(Layer(_disc(), effects=[Blur(0.3)]))))
    reference = _render(Layer(_band(), mask=Mask(_disc(), feather=0.3)))
    assert np.abs(image - reference).max() <= 1, np.abs(image - reference).max()


def test_precomp_content_with_precomp_matte():
    """The content's precomp lives in the accumulators the matte's precomp uses next."""
    image = _render(
        Layer(Composition(Layer(_band())), matte="alpha"),
        Layer(Composition(Layer(_disc(), effects=[Blur(0.3)]))),
    )
    reference = _render(Layer(_band(), mask=Mask(_disc(), feather=0.3)))
    assert np.abs(image - reference).max() <= 1, np.abs(image - reference).max()


def test_matte_layer_mask_is_applied():
    right_half = Rectangle(width=6, height=6).set_fill("#FFFFFF", 1).set_stroke(width=0).move_to((3, 0, 0))
    image = _render(Layer(_band(), matte="alpha"), Layer(_disc(), mask=Mask(right_half)))
    whole = _render(Layer(_band(), mask=Mask(_disc())))
    assert whole[72, 128 - 15, 0] == 255
    assert image[72, 128 - 15, 0] == 0, "the matte's own mask did not cut the left half of the disc"
    assert np.abs(image[:, 128 + 2:] - whole[:, 128 + 2:]).max() <= 1


def test_inverted_luma_matte_with_effects():
    image = _render(Layer(_band(), matte="luma_inv"), Layer(_disc(), effects=[Blur(0.3)]))
    reference = _render(Layer(_band(), mask=Mask(_disc(), feather=0.3, invert=True, luma=True)))
    assert np.abs(image - reference).max() <= 1, np.abs(image - reference).max()


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except AssertionError as error:
                failures += 1
                print(f"BAD {name}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
