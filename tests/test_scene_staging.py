"""What `play` puts on stage and where (parts of a formula, a mounted composition), a skipped prefix, the background.

Run it directly (`python tests/test_scene_staging.py`) or with pytest.

- Animating a part of something on stage (`tex["x"]`, `svg["id"]`, a slice)
  used to make that new group a scene root: the parent was flattened in
  `self.mobjects` and the part drawn last, so an SVG bulb lost its filament
  under the re-drawn glass. A group made only of parts that roots already draw
  is now left out, as ManimGL's `begin_animations` does; a group that gathers
  roots, or brings points or updaters of its own, is still added.

No GPU: the scenes are driven directly with `capture_t` far ahead, so no frame
is ever drawn.
"""
import sys
import warnings

import numpy as np

from janim import (
    DOWN,
    LEFT,
    ORIGIN,
    RED,
    RIGHT,
    UP,
    Blur,
    Broadcast,
    Circle,
    CircleIndicate,
    Circumscribe,
    Composition,
    FadeIn,
    FadeOut,
    FadeTransform,
    Flash,
    FlashAround,
    FlashUnder,
    FlashyFadeIn,
    FocusOn,
    Layer,
    Mask,
    Scene,
    ShowCreationThenDestructionAround,
    ShowCreationThenFadeAround,
    ShowPassingFlashAround,
    ShowPassingFlashWithThinningStrokeWidth,
    Square,
    Text,
    TransformFromCopy,
    TransformMatchingShapes,
    VGroup,
)
from janim.scene.scene import family_lookup


def _scene(cls=Scene):
    scene = cls(fps=10, resolution=(64, 36), progress=False)
    scene.capture_t = 1.0e9                      # never reached: nothing is drawn, no device is opened
    return scene


def _drawn(layer):
    return family_lookup(layer.content)


# ---- parts of something on stage --------------------------------------------------------


def test_animating_a_formula_part_keeps_its_parent():
    scene = _scene()
    text = Text("x + y")
    other = Square()
    scene.add(text, other)
    scene.play(text["x"].animate.set_color(RED), run_time=0.2)
    assert scene.mobjects == [scene.frame, text, other], [type(mob).__name__ for mob in scene.mobjects]
    assert np.allclose(text[0].fill_rgba[0, :3], (0xFC / 255, 0x62 / 255, 0x55 / 255), atol=1e-3), "the part is animated"


def test_animating_a_slice_of_overlapping_parts_keeps_the_draw_order():
    # The bulb: the glass first, the filament on top. Animating the glass must not draw it last.
    glass = Circle(radius=1.0, fill_opacity=1.0)
    filament = Square(side_length=0.4, fill_opacity=1.0)
    bulb = VGroup(glass, filament)
    scene = _scene()
    scene.add(bulb)
    scene.play(bulb[0:1].animate.set_fill(RED), run_time=0.2)
    assert scene.mobjects == [scene.frame, bulb], [type(mob).__name__ for mob in scene.mobjects]
    assert bulb.submobjects == [glass, filament]


def test_a_part_view_with_an_updater_is_still_added():
    scene = _scene()
    text = Text("ab")
    scene.add(text)
    view = text["a"]
    view.add_updater(lambda mob, dt: None)
    scene.play(view.animate.shift(UP), run_time=0.2)
    assert view in scene.mobjects, "a group with updaters of its own must become a root, or they never run"


def test_a_group_of_roots_still_becomes_their_root():
    # Unchanged on purpose: VGroup(a, b) of two roots is added and draws them last, as before.
    scene = _scene()
    a, b, c = Square(), Circle(), Square().shift(RIGHT)
    scene.add(a, b, c)
    group = VGroup(a, b)
    scene.play(group.animate.shift(UP), run_time=0.2)
    assert scene.mobjects == [scene.frame, c, group]


def test_a_group_with_a_new_member_is_still_added():
    scene = _scene()
    text = Text("ab")
    scene.add(text)
    new = Square()
    group = VGroup(*text["a"], new)
    scene.play(FadeIn(group), run_time=0.2)
    assert group in scene.mobjects


def test_fading_out_a_part_still_removes_it():
    scene = _scene()
    text = Text("ab")
    scene.add(text)
    first, second = text
    scene.play(FadeOut(text["a"]), run_time=0.2)
    members = family_lookup(scene.mobjects)
    assert first not in members and second in members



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
