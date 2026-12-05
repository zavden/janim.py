"""`set_fill_by_gradient(*colors, direction=RIGHT)` is a true linear ramp.

Run it directly (`python tests/test_gradient_direction.py`) or with pytest.

Without a direction the colours go to the POINTS by their index along the path
(ManimGL 1.7.2's per-point colour, which rainbow strokes need): on a rectangle
that is four corners of colour blended across the fill's triangles, a grey
with a diagonal seam, not a ramp, although two tutorials (c3_01/06,
c3_03/05) used it as a luma ramp. ManimGL's master (2026-08,
`set_fill(gradient_direction=)`) and ManimCE 0.22 (`sheen_direction`) both
lay a fill's colours ACROSS the shape. With `direction` the colours now run
across the bounding box along it (the first at the back): every point takes
the colour where it lies, and a fill gets a per-pixel ramp (the SVG
gradients' `FillGradient`), which moves and turns with the shape.

Along a direction the colours mix LINEARLY by channel (`by="channels"`), as
both references do: ManimGL master's fill shader is `mix(fill_rgba,
fill_rgba_end, t)` (new_manimgl, shaders/inserts/fill_color.wgsl) and ManimCE
0.22 renders BLACK→WHITE as 13/64/128/191/242 at t = .05/.25/.5/.75/.95
(measured 2026-12-05), 255·t. The colour values are sRGB-encoded and the
renderer writes the ramp's texel as the pixel, so the rendered ramp is 255·t
too, not a mix in linear light. When `direction` was added the ramp mixed the
squares (GL 1.7's `interpolate_color`), 255·sqrt(t): about 180 half way, a
ramp neither reference draws. Without `direction` nothing changed: the
per-point gradient keeps GL 1.7's squares.

The first tests need no GPU; the last renders the ramp.
"""
import sys

import numpy as np

from janim import BLACK, BLUE, DOWN, ORIGIN, RED, RIGHT, UP, WHITE, YELLOW, Rectangle, Scene, Square, VGroup, color_gradient, render_frame
from janim.core.gradients import active_fill_gradient


def _ramp():
    return Rectangle(width=8, height=4).set_fill_by_gradient(BLACK, WHITE, direction=RIGHT)


def test_direction_lays_the_colours_across_the_box():
    ramp = _ramp().set_fill(opacity=1)
    gradient = ramp.fill_gradient
    assert gradient is not None and gradient.kind == "linear"
    x = ramp.points[:, 0].astype(np.float64)
    expected = (x - x.min()) / (x.max() - x.min())
    np.testing.assert_allclose(gradient.uv[:, 0], expected, atol=1e-6)
    np.testing.assert_allclose(gradient.uv[:, 1], 0)
    np.testing.assert_allclose(ramp.fill_rgba[:, 0], expected, atol=1e-6)
    np.testing.assert_allclose(gradient.ramp[:, 0], np.linspace(0, 1, len(gradient.ramp)), atol=1e-6)
    np.testing.assert_allclose(gradient.ramp[0, :3], 0)
    np.testing.assert_allclose(gradient.ramp[-1], 1)
    assert active_fill_gradient(ramp) is gradient


def test_ramp_follows_opacity_and_yields_to_a_colour():
    ramp = _ramp()
    assert active_fill_gradient(ramp) is not None, "set before the opacity, as the tutorials do"
    ramp.set_fill(opacity=0.5)
    assert active_fill_gradient(ramp) is not None
    ramp.set_fill(RED)
    assert active_fill_gradient(ramp) is None, "a plain colour replaces the ramp"


def test_group_gets_one_gradient():
    left = Square(side_length=2).move_to((-1, 0, 0))
    right = Square(side_length=2).move_to((1, 0, 0))
    VGroup(left, right).set_fill_by_gradient(BLUE, YELLOW, direction=RIGHT)
    assert left.fill_gradient.uv[:, 0].min() == 0 and abs(left.fill_gradient.uv[:, 0].max() - 0.5) < 1e-6
    assert abs(right.fill_gradient.uv[:, 0].min() - 0.5) < 1e-6 and right.fill_gradient.uv[:, 0].max() == 1


def test_diagonal_and_reversed_directions():
    square = Square(side_length=2).set_fill_by_gradient(BLACK, WHITE, direction=UP + RIGHT)
    corners = {tuple(np.round(point[:2]).astype(int)): t for point, t in zip(square.points, square.fill_gradient.uv[:, 0])}
    assert abs(corners[(-1, -1)]) < 1e-6 and abs(corners[(1, 1)] - 1) < 1e-6 and abs(corners[(1, -1)] - 0.5) < 1e-6
    square.set_fill_by_gradient(BLACK, WHITE, direction=DOWN)
    corners = {tuple(np.round(point[:2]).astype(int)): t for point, t in zip(square.points, square.fill_gradient.uv[:, 0])}
    assert abs(corners[(-1, 1)]) < 1e-6 and abs(corners[(1, -1)] - 1) < 1e-6


def test_stroke_takes_the_colour_where_each_point_lies():
    square = Square(side_length=2).set_color_by_gradient(BLACK, WHITE, direction=RIGHT)
    x = square.points[:, 0].astype(np.float64)
    np.testing.assert_allclose(square.stroke_rgba[:, 0], (x + 1) / 2, atol=1e-6)


def test_without_direction_nothing_changed():
    """The per-point (path index) gradient that rainbow strokes rely on."""
    square = Square().set_fill_by_gradient(RED, BLUE).set_stroke_by_gradient(RED, YELLOW, BLUE)
    assert square.fill_gradient is None
    np.testing.assert_array_equal(square.fill_rgba[:, :3], color_gradient((RED, BLUE), len(square.points))[:, :3])
    np.testing.assert_array_equal(square.stroke_rgba[:, :3], color_gradient((RED, YELLOW, BLUE), len(square.points))[:, :3])


def test_bad_direction_is_refused():
    for direction in (ORIGIN, (1, 0), (np.nan, 0, 0)):
        try:
            Square().set_fill_by_gradient(RED, BLUE, direction=direction)
        except ValueError:
            continue
        raise AssertionError(f"direction={direction!r} was accepted")


class _Ramp(Scene):
    def construct(self):
        self.add(_ramp().set_fill(opacity=1).set_stroke(width=0))
        self.wait(0.1)


def test_rendered_ramp_has_no_seam():
    """Every column one grey, the grey 255·t (t at the pixel's centre), and ManimCE 0.22's five
    measured greys where it measured them."""
    image = render_frame(_Ramp, 0.05, fps=10, resolution=(854, 480))[:, :, 0].astype(int)
    columns = np.arange(195, 660)                         # inside the rectangle, x 187…667 and y 120…360
    inside = image[150:330, columns]
    spread = inside.max(axis=0) - inside.min(axis=0)
    assert spread.max() <= 1, f"a column varies by {spread.max()}: a seam"
    x = (columns + 0.5 - 427) / (854 / (8 * 16 / 9))
    t = np.clip((x + 4) / 8, 0, 1)
    worst = np.abs(inside[90] - 255 * t).max()
    assert worst <= 2, f"the profile is {worst:.1f} off the ramp"
    for proportion, grey in zip((0.05, 0.25, 0.5, 0.75, 0.95), (13, 64, 128, 191, 242)):
        column = np.argmin(np.abs(t - proportion))
        assert abs(inside[90, column] - grey) <= 2, f"t = {proportion}: {inside[90, column]}, ManimCE {grey}"


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except (AssertionError, TypeError) as error:
                failures += 1
                print(f"BAD {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
