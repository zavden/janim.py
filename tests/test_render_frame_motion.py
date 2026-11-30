"""render_frame_motion takes n sub-exposures, each at its own instant.

Run it directly (`python tests/test_render_frame_motion.py`) or with pytest (GPU).

It used to call `render_frame(scene, t_k)` for each instant, and `render_frame`
snaps to the scene's frame grid: the n instants inside one frame interval fell
on one or two frames (a double image), and the scene ran n times. It now runs
the scene once on its own clock and, inside the shutter, splits the frame's
dt at the exposures and samples the playing animation at each instant.

The references are stills of the same bar placed by hand where each exposure
should see it, averaged in linear light: an animation at alpha
(K - 1/2 + u) / count and a dt-updater at clock (K + u) / fps, for the frame K at
t (the first whose clock reaches t) and the offsets u = shutter((k + 1/2) / n - 1/2).
"""
import math
import sys

import numpy as np

from janim import RIGHT, WHITE, Rectangle, Scene, linear, render_frame, render_frame_motion
from janim.core.colorspace import linear_to_srgb, srgb_to_linear


FPS = 30
SIZE = (256, 144)
TO_LINEAR = np.array([srgb_to_linear(value / 255) for value in range(256)])


def _bar(x):
    return Rectangle(width=0.3, height=3).set_fill(WHITE, 1).set_stroke(width=0).move_to((x, 0, 0))


class Slide(Scene):
    """x from -6 to 6 in one second: 0.4 units a frame at 30 fps."""

    runs = 0

    def construct(self):
        type(self).runs += 1
        bar = _bar(-6)
        self.add(bar)
        self.play(bar.animate.move_to((6, 0, 0)), run_time=1.0, rate_func=linear)
        self.wait(0.2)


class Drift(Scene):
    """The same speed from a dt-updater: x = -6 + 12 · clock."""

    def construct(self):
        bar = _bar(-6)
        bar.add_updater(lambda m, dt: m.shift(RIGHT * (12 * dt)))
        self.add(bar)
        self.wait(1.0)


class Still(Scene):
    x = 0.0

    def construct(self):
        self.add(_bar(type(self).x))
        self.wait(0.1)


def _offsets(n, shutter):
    return [shutter * ((k + 0.5) / n - 0.5) for k in range(n)]


def _average_of_stills(positions):
    total = 0.0
    for x in positions:
        Still.x = x
        total = total + TO_LINEAR[render_frame(Still, 0.05, fps=FPS, resolution=SIZE)]
    to_srgb = np.vectorize(linear_to_srgb, otypes=[np.float64])
    return np.clip(np.rint(255 * to_srgb(total / len(positions))), 0, 255).astype(int)


def _check(image, reference, what):
    worst = int(np.abs(image.astype(int) - reference).max())
    assert worst <= 2, f"{what}: differs from the average of the stills by {worst}"


def test_animation_sub_exposures():
    frame, count = 15, 30
    for n, shutter in ((4, 1.0), (8, 0.5)):
        image = render_frame_motion(Slide, frame / FPS, n=n, shutter=shutter, fps=FPS, resolution=SIZE)
        positions = [-6 + 12 * (frame - 0.5 + u) / count for u in _offsets(n, shutter)]
        _check(image, _average_of_stills(positions), f"n={n} shutter={shutter}")


def test_updater_sub_exposures():
    frame, n, shutter = 15, 4, 1.0
    image = render_frame_motion(Drift, frame / FPS, n=n, shutter=shutter, fps=FPS, resolution=SIZE)
    positions = [-6 + 12 * (frame + u) / FPS for u in _offsets(n, shutter)]
    _check(image, _average_of_stills(positions), "dt-updater")


def test_shutter_wider_than_a_frame():
    """The finer-clock call some scripts use (shutter = n) spans n frames."""
    frame, count, n = 15, 30, 4
    image = render_frame_motion(Slide, frame / FPS, n=n, shutter=float(n), fps=FPS, resolution=SIZE)
    positions = [-6 + 12 * (frame - 0.5 + u) / count for u in _offsets(n, float(n))]
    _check(image, _average_of_stills(positions), "shutter=n")


def test_the_scene_runs_once():
    Slide.runs = 0
    render_frame_motion(Slide, 0.5, n=8, fps=FPS, resolution=SIZE)
    assert Slide.runs == 1, f"the scene ran {Slide.runs} times for one still"


def test_one_exposure_is_the_frame_at_t():
    """The frame whose clock first reaches t. On the grid (t = 0.5 = 15/30) that is frame 15,
    which render_frame gives for t a hair earlier: render_frame(0.5) itself draws frames 15
    AND 16 (the clock lands one ulp short of 0.5, both pass its test) and returns 16."""
    for t, same in ((0.51, 0.51), (0.49, 0.49), (0.5, 0.5 - 1e-9), (2.0, 2.0)):
        sharp = render_frame(Slide, same, fps=FPS, resolution=SIZE)
        assert np.array_equal(render_frame_motion(Slide, t, n=1, fps=FPS, resolution=SIZE), sharp), t


def test_shutter_must_be_finite_and_nonnegative():
    for shutter in (-0.5, math.nan, math.inf):
        try:
            render_frame_motion(Slide, 0.5, n=2, shutter=shutter, fps=FPS, resolution=SIZE)
        except ValueError:
            continue
        raise AssertionError(f"shutter={shutter} was accepted")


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
