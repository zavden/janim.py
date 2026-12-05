"""What `play` puts on stage and where (parts of a formula, a mounted composition), a skipped prefix, the background.

Run it directly (`python tests/test_scene_staging.py`) or with pytest.

- Animating a part of something on stage (`tex["x"]`, `svg["id"]`, a slice)
  used to make that new group a scene root: the parent was flattened in
  `self.mobjects` and the part drawn last, so an SVG bulb lost its filament
  under the re-drawn glass. A group made only of parts that roots already draw
  is now left out, as ManimGL's `begin_animations` does; a group that gathers
  roots, or brings points or updaters of its own, is still added. Like GL,
  play looks again after `begin`, so a view that `begin` pads with members of
  its own (a `Transform`'s align_data) is added and those members are drawn.
- With a mounted `Composition`, what an animation builds for itself
  (`Circumscribe`'s outline, `Flash`'s lines, the copies of `TransformFromCopy`
  or `TransformMatchingShapes`) was in no layer and never drawn. It now joins
  the first layer that draws what it decorates (the top plain layer for a
  point), for the length of the animation. What the scene adds is still drawn
  only when a layer holds it, and a scene that files its additions in layers
  itself (the series' `LessonScene`) is left alone: nothing is drawn twice.
- `self.camera.background_color = c` (ManimCE's spelling) did nothing; it
  sets the background's RGB now and keeps its opacity.
- While a snapshot skips the prefix (`render_from` in one process), updaters
  were not run at all; they now get the `dt` of every skipped frame, as in
  ManimGL, so a clock kept in a closure is not left behind. A skipped play
  jumps to its end, ticks the updaters and then finishes (GL's order), so an
  animated mobject with an updater ends where the full render leaves it.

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
    Succession,
    Text,
    Transform,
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


def _drawn_members_of_a_padded_view(wrap, run_time):
    """`Transform(text["x"], three squares)`: begin pads the view with two members of its own
    (align_data). Per frame, how many of the view's members with points are on stage."""
    scene = _scene()
    text = Text("x + y")
    scene.add(text)
    view = text["x"]
    target = VGroup(*(Square(side_length=0.3).shift(RIGHT * k) for k in range(3))).shift(DOWN)
    seen = []
    scene.frame_hook = lambda s: seen.append(
        sum(1 for mob in view.get_family() if mob.has_points() and mob in family_lookup(s.mobjects)),
    )
    scene.play(wrap(Transform(view, target)), run_time=run_time)
    return seen


def test_a_part_view_that_begin_pads_is_drawn():
    """play looked at the view before begin, when all its members were glyphs the text draws, and
    left it out; begin then gave it two more, which were never drawn (1 member a frame instead of
    3). ManimGL's begin_animations looks after begin; play looks again there."""
    seen = _drawn_members_of_a_padded_view(lambda animation: animation, 0.3)
    assert seen == [3, 3, 3], seen


def test_a_part_view_that_a_later_turn_pads_is_drawn():
    """The same view padded by the second turn of a Succession: one member (the glyph) through the
    first turn, the three from the turn that pads it."""
    seen = _drawn_members_of_a_padded_view(lambda animation: Succession(FadeIn(Square().shift(UP * 2)), animation), 1.0)
    assert seen == [1] * 5 + [3] * 5, seen


# ---- a mounted composition -------------------------------------------------------------------

INDICATIONS = (
    ("Circumscribe", lambda target: Circumscribe(target)),
    ("FlashAround", lambda target: FlashAround(target)),
    ("FlashUnder", lambda target: FlashUnder(target)),
    ("Flash", lambda target: Flash(target)),
    ("FocusOn", lambda target: FocusOn(target)),
    ("ShowPassingFlashAround", lambda target: ShowPassingFlashAround(target)),
    ("ShowCreationThenFadeAround", lambda target: ShowCreationThenFadeAround(target)),
    ("ShowCreationThenDestructionAround", lambda target: ShowCreationThenDestructionAround(target)),
    ("CircleIndicate", lambda target: CircleIndicate(target)),
    ("Broadcast", lambda target: Broadcast(target, n=2, run_time=0.6)),
    ("ShowPassingFlashWithThinningStrokeWidth", lambda target: ShowPassingFlashWithThinningStrokeWidth(target, n_segments=3)),
)


def _two_layers():
    below, target = Square().shift(LEFT * 3), Square(fill_opacity=0.5)
    composition = Composition(Layer(target), Layer(below))
    return composition, target, below


def test_indications_draw_in_the_layer_of_their_target():
    for name, make in INDICATIONS:
        scene = _scene()
        composition, target, below = _two_layers()
        scene.use_composition(composition)
        top, bottom = composition.layers
        animation = make(target)
        seen = []
        scene.frame_hook = lambda s: seen.append([mob for mob in top.content if mob is not target])
        scene.play(animation, run_time=0.6)
        extras = [mob for frame in seen for mob in frame]
        assert extras and all(any(m.has_points() for m in mob.get_family()) for mob in extras), f"{name}: nothing of its own in the target's layer"
        assert bottom.content == [below], f"{name}: the other layer changed"
        assert top.content == [target], f"{name}: left {top.content} behind"


def test_flashy_fade_in_places_its_flash_not_the_mobject():
    scene = _scene()
    target = Square()
    layer = Layer(target)
    scene.use_composition(Composition(layer))
    seen = []
    scene.frame_hook = lambda s: seen.append(len(layer.content))
    scene.play(FlashyFadeIn(target), run_time=0.4)
    assert max(seen) == 2 and layer.content == [target], (seen, layer.content)


def test_a_flash_at_a_point_goes_to_the_top_plain_layer():
    scene = _scene()
    plain, masked, blurred = Layer(Square()), Layer(Circle(), mask=Mask(Square())), Layer(Circle(), effects=[Blur(0.1)])
    scene.use_composition(Composition(plain, masked, blurred))
    seen = []
    scene.frame_hook = lambda s: seen.append((len(plain.content), len(masked.content), len(blurred.content)))
    scene.play(Flash(ORIGIN), run_time=0.4)
    assert seen[0] == (1 + 12, 1, 1), seen[0]
    assert (len(plain.content), len(masked.content), len(blurred.content)) == (1, 1, 1)


def test_a_flash_with_no_layer_to_go_to_warns():
    """The warning names the line of the play, also when a Succession turn (deeper in the play
    loop) raises it: a fixed stacklevel pointed into composition.py from there."""
    for name, make in (
        ("play", lambda: Flash(ORIGIN)),
        ("a Succession turn", lambda: Succession(FadeIn(Square()), Flash(ORIGIN))),
    ):
        scene = _scene()
        scene.use_composition(Composition(Layer(Square(), mask=Mask(Circle()))))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            line = sys._getframe().f_lineno + 1
            scene.play(make(), run_time=0.4)
        mine = [item for item in caught if "no layer to draw it in" in str(item.message)]
        assert mine, f"{name}: {[str(item.message) for item in caught]}"
        assert {(item.filename, item.lineno) for item in mine} == {(__file__, line)}, (
            f"{name}: {sorted({(item.filename, item.lineno) for item in mine})}"
        )


def test_a_matte_coverage_layer_is_not_a_home():
    scene = _scene()
    target = Square()
    picture, coverage = Layer(Circle(), matte="alpha"), Layer(target)
    scene.use_composition(Composition(picture, coverage, Layer(Circle().shift(RIGHT))))
    top = scene.composition.layers[2]
    seen = []
    scene.frame_hook = lambda s: seen.append(len(top.content))
    scene.play(Circumscribe(target), run_time=0.4)
    assert coverage.content == [target] and max(seen) == 2, (coverage.content, seen)


def test_copies_of_transforms_draw_where_their_source_is():
    scene = _scene()
    source, other = Square(fill_opacity=1), Circle().shift(RIGHT * 3)
    layer = Layer(source)
    scene.use_composition(Composition(layer, Layer(other)))
    target = Circle().shift(DOWN * 2)
    seen = []
    scene.frame_hook = lambda s: seen.append(len(layer.content))
    scene.play(TransformFromCopy(source, target), run_time=0.4)
    assert max(seen) == 2, seen
    assert layer.content == [source, target], "TransformFromCopy leaves its target where the copy was"

    scene = _scene()
    source = Text("ab")
    layer = Layer(source)
    scene.use_composition(Composition(layer))
    seen = []
    scene.frame_hook = lambda s: seen.append(len(layer.content))
    scene.play(TransformMatchingShapes(source, Text("ba").shift(DOWN)), run_time=0.4)
    assert max(seen) == 2 and len(layer.content) == 1 and layer.content[0] is not source, (seen, layer.content)

    scene = _scene()
    source = Square()
    layer = Layer(source)
    scene.use_composition(Composition(layer))
    seen = []
    scene.frame_hook = lambda s: seen.append(len(layer.content))
    scene.play(FadeTransform(source, Circle()), run_time=0.4)
    assert max(seen) == 2 and len(layer.content) == 1, (seen, layer.content)


def test_a_target_a_layer_holds_already_is_not_drawn_twice():
    scene = _scene()
    source, target = Square(), Circle().shift(RIGHT * 3)
    first, second = Layer(source), Layer(target)
    scene.use_composition(Composition(first, second))
    seen = []
    scene.frame_hook = lambda s: seen.append(len(first.content))
    scene.play(TransformFromCopy(source, target), run_time=0.4)
    assert max(seen) == 2, "the copy is drawn while it moves"
    assert first.content == [source] and second.content == [target], (first.content, second.content)


def test_a_later_turn_of_a_succession_shows_its_own_at_its_turn():
    """With a composition, what a LATER turn of a Succession builds for itself joins the layer
    when that turn begins, as the turn's other mobjects reach the stage then: placed when the
    play began, FlashAround's whole outline and TransformFromCopy's copy were drawn through the
    first turn (frames 1-10 here), and FlashAround's outline also in a scene that files its
    additions in layers (the series' LessonScene)."""
    for scene_class in (Scene, FilingScene):
        for name, make in (
            ("FlashAround", lambda source: FlashAround(source)),
            ("TransformFromCopy", lambda source: TransformFromCopy(source, Circle().shift(DOWN * 2))),
        ):
            scene = _scene(scene_class)
            source = Square(fill_opacity=1)
            layer = Layer(source)
            scene.use_composition(Composition(layer, Layer(Circle().shift(RIGHT * 3))))
            second = make(source)
            own = family_lookup([second.mobject])
            seen = []
            scene.frame_hook = lambda s: seen.append(
                any(mob in own for members in s.composition.content_lists() for mob in members),
            )
            scene.play(Succession(FadeIn(Square().shift(UP * 2)), second), run_time=2.0)
            assert not any(seen[:10]), f"{scene_class.__name__} {name}: drawn in the first turn {seen[:10]}"
            assert all(seen[10:19]), f"{scene_class.__name__} {name}: not drawn in its own turn {seen[10:]}"


def test_what_the_scene_adds_still_needs_a_layer():
    scene = _scene()
    layer = Layer(Square())
    scene.use_composition(Composition(layer))
    new = Circle()
    scene.play(FadeIn(new), run_time=0.2)
    assert new not in _drawn(layer) and new in scene.mobjects


class FilingScene(Scene):
    """Files every addition in its top layer, as the series' LessonScene does."""

    def add(self, *mobjects, recurse=True):
        super().add(*mobjects, recurse=recurse)
        if self.composition is not None:
            top = self.composition.layers[-1].content
            for mob in mobjects:
                if mob not in top:
                    top.append(mob)
        return self


def test_a_scene_that_files_its_additions_is_left_alone():
    scene = _scene(FilingScene)
    target = Square()
    first, second = Layer(target), Layer(Circle())
    scene.use_composition(Composition(first, second))
    seen = []
    scene.frame_hook = lambda s: seen.append((len(first.content), len(second.content)))
    scene.play(Circumscribe(target), run_time=0.4)
    assert set(seen) == {(1, 2)}, seen


def test_without_a_composition_nothing_changes():
    scene = _scene()
    target = Square()
    scene.add(target)
    seen = []
    scene.frame_hook = lambda s: seen.append(len(s.mobjects))
    scene.play(Circumscribe(target), run_time=0.4)
    assert set(seen) == {3} and scene.mobjects == [scene.frame, target]


# ---- a skipped prefix ---------------------------------------------------------------------------


class Clocks(Scene):
    """A clock kept in a closure and a dot only a layer holds, both driven by dt, across a checkpoint."""

    def construct(self):
        self.clock = [0.0]
        self.seen = []
        self.dot = Square(side_length=0.2).shift(LEFT * 3)
        self.dot.add_updater(lambda mob, dt: mob.shift(RIGHT * dt))
        ticker = Square().set_opacity(0)
        ticker.add_updater(lambda mob, dt: self.clock.__setitem__(0, self.clock[0] + dt))
        self.add(ticker)
        self.use_composition(Composition(Layer(self.dot)))
        self.play(FadeIn(Circle()), run_time=0.5)
        self.wait(0.7)
        self.checkpoint("after")
        self.frame_hook = lambda s: self.seen.append((self.clock[0], float(self.dot.get_center()[0])))
        self.wait(0.3)


def test_a_skipped_prefix_still_ticks_the_updaters():
    full = _scene(Clocks)
    full.run()
    skipped = _scene(Clocks)
    skipped.skipping, skipped.skip_until = True, "after"     # what render_from does with a valid snapshot
    skipped.run()
    assert skipped.frames == full.frames and len(skipped.seen) == len(full.seen) == 3
    assert np.allclose(skipped.seen, full.seen, rtol=0, atol=1e-12), f"skipped {skipped.seen} != full {full.seen}"


def _animated_spinner(suspend):
    class AnimatedSpinner(Scene):
        """A square only a layer holds, moved by a dt updater AND animated, across a checkpoint."""

        def construct(self):
            self.seen = []
            spinner = Square(side_length=0.3)
            spinner.add_updater(lambda mob, dt: mob.shift(RIGHT * dt))
            self.use_composition(Composition(Layer(spinner)))
            self.play(spinner.animate(suspend_mobject_updating=suspend).move_to(UP), run_time=1.0)
            self.wait(0.5)
            self.checkpoint("after")
            self.frame_hook = lambda s: self.seen.append(float(spinner.get_center()[0]))
            self.wait(0.2)

    return AnimatedSpinner


def test_a_skipped_play_ends_where_the_full_render_does():
    """A full render ends the play with finish, which puts the animated square at UP (x = 0) over
    what its updater did during the play; a skipped play finished first and then ticked the
    updater, so the square ended 1 s of updater further (x 1.6, 1.7 after the checkpoint instead
    of 0.6, 0.7). ManimGL's order: interpolate to the end, tick, finish. With the updater suspended
    by the animation, the ticks must not move it either."""
    for suspend in (False, True):
        full = _scene(_animated_spinner(suspend))
        full.run()
        skipped = _scene(_animated_spinner(suspend))
        skipped.skipping, skipped.skip_until = True, "after"
        skipped.run()
        assert np.allclose(full.seen, [0.6, 0.7], rtol=0, atol=1e-6), (suspend, full.seen)
        assert np.allclose(skipped.seen, full.seen, rtol=0, atol=1e-12), f"suspend={suspend}: skipped {skipped.seen} != full {full.seen}"


# ---- the camera background -------------------------------------------------------------------


def test_background_color_sets_the_background():
    scene = _scene()
    assert scene.camera.background_color == "#000000"
    scene.camera.background_color = "#ECE6E2"
    assert np.allclose(scene.camera.background, (0xEC / 255, 0xE6 / 255, 0xE2 / 255, 1.0)), scene.camera.background
    assert scene.camera.background_color == "#ECE6E2"
    clear = Scene(fps=10, resolution=(64, 36), progress=False, transparent=True)
    clear.camera.background_color = RED
    assert clear.camera.background[3] == 0, "a transparent render must stay transparent"
    assert clear.camera.background_color == "#FC6255"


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
