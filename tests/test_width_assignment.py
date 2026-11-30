"""`m.width = x` keeps ManimGL's meaning, and says so when the scene meant ManimCE's.

Run it directly (`python tests/test_width_assignment.py`) or with pytest.

`width`, `height` and `depth` are properties that READ the geometry, as ManimCE's do,
and an assignment stores a plain attribute that reads back from then on, as in ManimGL
(where they are plain attributes: `ImageMobject`, `Prism` and `BarChart` store their
parameters under these names, and GL scenes subclass that way). ManimCE's setter
resizes instead (CE 0.22.0 measured on itself, 2026-11-30: `Square(2).width = 4` →
4 × 4, `Rectangle(2, 1).height = 3` → 6 × 3, an empty VGroup stays 0). Until
2026-11-30 the CE line was accepted in silence; it now warns when a number reaches a
built mobject whose size it does not match, which is exactly when CE would have
resized it. GL's ways of storing a parameter stay silent and keep working.

No GPU.
"""
import sys
import warnings

import numpy as np

from janim import CameraFrame, Circle, ImageMobject, Rectangle, Square, ValueTracker, VGroup


def _caught(action):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        action()
    return [str(warning.message) for warning in caught if issubclass(warning.category, UserWarning)]


def test_ce_style_assignment_warns_and_resizes_nothing():
    square = Square(side_length=2.0)

    def assign():
        square.width = 4

    messages = _caught(assign)
    assert len(messages) == 1 and "set_width(4)" in messages[0], f"warnings: {messages}"
    assert np.isclose(square.get_width(), 2.0), "the geometry is GL's: untouched"
    assert square.width == 4, "and the attribute reads back, as in GL"
    rect = Rectangle(width=2.0, height=1.0)

    def assign_height():
        rect.height = 3.0

    messages = _caught(assign_height)
    assert len(messages) == 1 and "set_height(3.0)" in messages[0], f"warnings: {messages}"


def test_images_and_the_camera_frame_warn_too():
    image = ImageMobject(np.zeros((20, 40, 3), dtype=np.uint8), height=2.0)   # its own copy of the property

    def assign_image():
        image.height = 3

    messages = _caught(assign_image)
    assert len(messages) == 1 and "set_height(3)" in messages[0], f"warnings: {messages}"
    assert np.isclose(image.get_height(), 2.0)
    frame = CameraFrame()                                                       # CE's `frame.width = …` zoom

    def assign_frame():
        frame.width = 10

    messages = _caught(assign_frame)
    assert len(messages) == 1 and "set_width(10)" in messages[0], f"warnings: {messages}"


def test_gl_ways_of_storing_a_parameter_stay_silent():
    class Stored(VGroup):
        def __init__(self, width=3.0, height=2.0):
            self.width = width                          # before the base constructor (GL's ImageMobject, Prism)
            super().__init__()
            self.height = height                        # empty still (GL's BarChart)
            self.add(Rectangle(width=width, height=height))
            self.width = width                          # the size it was just built at

    def build():
        return Stored()

    messages = _caught(build)
    assert messages == [], f"warnings: {messages}"
    stored = Stored()
    assert (stored.width, stored.height) == (3.0, 2.0)

    class Labelled(VGroup):
        def __init__(self):
            super().__init__(Square())
            self.height = Circle()                      # not a number: a part stored under that name

    labelled = Labelled()
    assert isinstance(labelled.height, Circle)

    class Picture(ImageMobject):
        def __init__(self, height=1.5):
            self.height = height                        # GL's ImageMobject stores it first
            super().__init__(np.zeros((4, 4, 3), dtype=np.uint8), height=height)

    flat = Square()

    def others():
        Picture()
        flat.depth = 1.0                                # a flat shape: no setter resizes its depth
        ValueTracker(1.0).width = 3                     # nothing to measure

    assert _caught(others) == []


def test_reads_answer_the_geometry():
    square = Square(side_length=2.0).scale(1.5)
    assert np.isclose(square.width, 3.0) and np.isclose(square.height, 3.0) and np.isclose(square.depth, 0.0)


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except Exception as error:
                failures += 1
                print(f"BAD {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
