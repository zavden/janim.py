"""Composed animations in time: Succession's turns, a group's time_span, a
lag_ratio handed to play, and matching transforms that copy in `begin`.

Run it directly (`python tests/test_composition_timing.py`) or with pytest.
No frame is drawn: the scenes here draw only frame 10**9, so `play` runs its
real loop (adding, beginning, interpolating, finishing, cleaning up) on the
CPU, and a `frame_hook` reads the stage after every frame.
"""
import shutil
import sys

import numpy as np

from janim import (
    DOWN,
    LEFT,
    ORIGIN,
    RIGHT,
    UP,
    AnimationGroup,
    ApplyMethod,
    Broadcast,
    Circle,
    Dot,
    FadeIn,
    FadeOut,
    Flash,
    LaggedStart,
    LaggedStartMap,
    Scene,
    ShowPassingFlashWithThinningStrokeWidth,
    Square,
    Succession,
    Tex,
    TransformMatchingShapes,
    TransformMatchingTex,
    Triangle,
    VGroup,
    Wait,
    linear,
    there_and_back,
)


def _quiet_scene(fps=10):
    return Scene(fps=fps, progress=False, frame_range=(10**9, 10**9))


def _on_stage(scene, mob):
    return any(mob in root.get_family() for root in scene.mobjects)


def _x(mob):
    return round(float(mob.get_center()[0]), 6)


def _require_latex():
    return shutil.which("latex") is not None and shutil.which("dvisvgm") is not None


class _Skip(Exception):
    pass


# ── Succession: each turn brings its mobject, and every turn runs ─────────────


def test_succession_brings_each_mobject_at_its_turn():
    """Succession(FadeIn(a), FadeIn(b), FadeIn(c)) over 3 s at 10 fps: b is
    not on the stage in frames 1-10 and c not in frames 1-20 (they used to
    sit there at full opacity until their turn, then fade in again)."""
    scene = _quiet_scene()
    a, b, c = (Square(side_length=0.5).set_fill("#FFFFFF", 1).shift(x * RIGHT) for x in (-2, 0, 2))
    rows = []
    scene.frame_hook = lambda s: rows.append((_on_stage(s, a), _on_stage(s, b), _on_stage(s, c)))
    scene.play(Succession(FadeIn(a), FadeIn(b), FadeIn(c)), run_time=3)
    assert len(rows) == 30
    assert all(row[0] for row in rows)
    assert [row[1] for row in rows] == [False] * 10 + [True] * 20, [row[1] for row in rows]
    assert [row[2] for row in rows] == [False] * 20 + [True] * 10, [row[2] for row in rows]
    # Each arrives on top, in its turn's order, and all end at full opacity.
    assert scene.mobjects[-3:] == [a, b, c]
    assert all(float(m.fill_rgba[:, 3].min()) == 1.0 for m in (a, b, c))


def test_succession_leaves_what_was_on_stage_on_stage():
    """Control: a later turn whose mobject the scene already holds changes
    nothing on the stage before its turn (FadeOut of a shown square), and a
    Succession over ONE mobject brings it with its first turn."""
    scene = _quiet_scene()
    shown, dot = Square(), Dot(LEFT)
    scene.add(shown)
    order = list(scene.mobjects)
    seen = []
    scene.frame_hook = lambda s: seen.append((_on_stage(s, shown), float(shown.fill_rgba[:, 3].max()), _on_stage(s, dot)))
    scene.play(Succession(Wait(1), FadeOut(shown), FadeIn(dot)), run_time=3)
    assert [row[0] for row in seen[:10]] == [True] * 10
    assert len({row[1] for row in seen[:10]}) == 1, "the square is untouched during the wait"
    assert [row[2] for row in seen] == [False] * 20 + [True] * 10
    assert shown not in scene.mobjects and scene.mobjects[: len(order) - 1] == order[:-1]
    scene = _quiet_scene()
    trav = Dot()
    scene.play(Succession(FadeIn(trav), ApplyMethod(trav.shift, RIGHT), ApplyMethod(trav.shift, UP)), run_time=1.5)
    assert np.allclose(trav.get_center(), RIGHT + UP, atol=1e-6)
    assert scene.mobjects.count(trav) == 1


def test_succession_runs_every_turn_even_shorter_than_a_frame():
    """Five shifts in 0.2 s at 10 fps (two frames): all five run, in order.
    The old code jumped from turn to turn by index and left turns 2 and 4
    (and, while skipping, every turn after the first) never begun."""
    scene = _quiet_scene()
    dots = [Dot(UP * k) for k in range(5)]
    scene.add(*dots)
    scene.play(Succession(*(ApplyMethod(dot.shift, RIGHT) for dot in dots)), run_time=0.2)
    assert [_x(dot) for dot in dots] == [1.0] * 5, [_x(dot) for dot in dots]
    scene = _quiet_scene()
    dots = [Dot(UP * k) for k in range(3)]
    late = Square()
    scene.add(*dots)
    scene.skipping = True                    # what render_from does with the stretch it skips
    scene.play(Succession(*(ApplyMethod(dot.shift, RIGHT) for dot in dots), FadeIn(late)), run_time=4)
    assert [_x(dot) for dot in dots] == [1.0] * 3, [_x(dot) for dot in dots]
    assert _on_stage(scene, late) and float(late.stroke_rgba[:, 3].max()) == 1.0


# ── a group's time_span places the whole group ────────────────────────────────


def test_animation_group_honours_its_time_span():
    """ManimGL maps a group's clock through its time_span since b44ba3d4 ("Fix
    LaggedStart time_spans", #2511): AnimationGroup(dot.animate.shift(2 RIGHT)
    linear, time_span=(0.5, 1)) at alpha (k + 0.5) / 10 puts the dot at -1 x5,
    -0.8, -0.4, 0, 0.4, 0.8. Janim moved it during the whole second."""
    scene = _quiet_scene()
    dot = Dot(LEFT)
    xs = []
    scene.frame_hook = lambda s: xs.append(round(float(dot.get_center()[0]), 3))
    group = AnimationGroup(dot.animate(rate_func=linear).shift(2 * RIGHT), time_span=(0.5, 1.0))
    assert group.get_run_time() == 1.0
    scene.play(group, run_time=1)
    assert np.allclose(xs, [-1, -1, -1, -1, -1, -0.8, -0.4, 0.0, 0.4, 0.8], atol=1e-3), xs
    assert np.allclose(dot.get_center(), RIGHT, atol=1e-6)


def test_time_span_of_a_succession_a_nested_group_and_a_lagged_map():
    """A Succession and a group inside another group take their span too; a
    LaggedStartMap's span is the group's, not every member's (ManimGL's)."""
    scene = _quiet_scene()
    first, second = Dot(LEFT), Dot(LEFT + UP)
    rows = []
    scene.frame_hook = lambda s: rows.append((_x(first), _x(second)))
    scene.play(
        Succession(
            first.animate(rate_func=linear).shift(RIGHT),
            second.animate(rate_func=linear).shift(RIGHT),
            time_span=(1.0, 2.0),
        ),
    )
    assert len(rows) == 20 and all(row == (-1.0, -1.0) for row in rows[:10]), rows[:11]
    assert rows[10][0] > -1.0 and rows[14][1] == -1.0 and rows[16][1] > -1.0, rows
    scene = _quiet_scene()
    inner = Dot(LEFT)
    outer = AnimationGroup(
        AnimationGroup(inner.animate(rate_func=linear).shift(2 * RIGHT), time_span=(1.0, 2.0)),
        Wait(2.0),
    )
    xs = []
    scene.frame_hook = lambda s: xs.append(_x(inner))
    scene.play(outer)
    assert xs[:10] == [-1.0] * 10 and xs[10] > -1.0, xs
    scene = _quiet_scene()
    dots = VGroup(*(Dot(UP * k) for k in range(3)))
    opacity = []
    scene.frame_hook = lambda s: opacity.append(float(dots[0].fill_rgba[:, 3].max()))
    mapped = LaggedStartMap(FadeIn, dots, time_span=(1.0, 2.0))
    assert all(anim.time_span is None for anim in mapped.animations) and mapped.time_span == (1.0, 2.0)
    scene.play(mapped)
    assert opacity[:10] == [0.0] * 10 and opacity[11] > 0, opacity


def test_a_group_without_time_span_keeps_its_clock():
    """Control: no time_span, the same arithmetic as before (alpha times the
    longest end), so every existing group plays bit for bit as it did."""
    dot = Dot(LEFT)
    group = LaggedStart(dot.animate(rate_func=linear).shift(2 * RIGHT), Wait(0.5), lag_ratio=0.5)
    group.begin()
    for alpha in (0.1, 0.37, 0.8):
        group.interpolate(alpha)
        assert _x(dot) == round(-1.0 + 2.0 * min(1.0, alpha * group.max_end_time), 6)
    group.finish()


def test_a_group_rate_func_is_not_applied_as_in_gl():
    """Control of a kept behaviour: ManimGL 1.7 leaves the dot at 0.5 of the
    way at alpha 0.5 with AnimationGroup(..., rate_func=there_and_back) (its
    AnimationGroup.interpolate never reads rate_func); CE 0.22 applies it
    (1.0). Janim keeps GL's: each child's own rate_func shapes it."""
    dot = Dot()
    group = AnimationGroup(dot.animate(rate_func=linear).shift(RIGHT), rate_func=there_and_back)
    group.begin()
    group.interpolate(0.5)
    assert _x(dot) == 0.5
    group.finish()


# ── a lag_ratio written by play re-times no group ─────────────────────────────


def _lagged_rows(lag_in_play, **group_kwargs):
    scene = _quiet_scene()
    a, b = Dot(LEFT + UP), Dot(LEFT + DOWN)
    rows = []
    scene.frame_hook = lambda s: rows.append((_x(a), _x(b)))
    pair = (a.animate(rate_func=linear).shift(2 * RIGHT), b.animate(rate_func=linear).shift(2 * RIGHT))
    if lag_in_play is None:
        scene.play(LaggedStart(*pair, **group_kwargs))
    else:
        scene.play(LaggedStart(*pair, **{"lag_ratio": 0.0, **group_kwargs}), lag_ratio=lag_in_play)
    return rows


def test_play_lag_ratio_leaves_a_group_as_gl():
    """play(LaggedStart(a, b, lag_ratio=0), lag_ratio=1) plays as LaggedStart(a, b, lag_ratio=0):
    1 s, both together, as ManimGL 1.7 and ManimCE 0.22 play it. The lag goes to the group's
    constructor; a play lag_ratio that re-timed the group also re-timed every animation built as a
    group (Flash, Broadcast...), and 3b1b's videos write it next to other animations, for those."""
    rows = _lagged_rows(1.0)
    assert rows == _lagged_rows(None, lag_ratio=0.0)
    assert len(rows) == 10 and all(row[0] == row[1] for row in rows), rows
    # play's run_time still stretches the group; its timings stay those it was built with.
    scene = _quiet_scene()
    group = LaggedStart(Wait(1), Wait(1), lag_ratio=0.0)
    timings = list(group.anims_with_timings)
    scene.play(group, lag_ratio=1.0, run_time=3)
    assert scene.frames == 30 and group.anims_with_timings == timings and group.max_end_time == 1.0


def test_play_lag_ratio_leaves_a_succession_alone():
    """A Succession's turns follow one another whatever the lag: Succession(Wait 1, FadeIn 1,
    Wait 1) lasts 3 s with or without play(..., lag_ratio=x), as in ManimGL, while the lag still
    staggers play's plain animations."""
    for lag in (None, 0.0, 0.5):
        scene = _quiet_scene()
        kwargs = {} if lag is None else {"lag_ratio": lag}
        scene.play(Succession(Wait(1.0), FadeIn(Square()), Wait(1.0)), FadeIn(Circle(), lag_ratio=0.5), **kwargs)
        assert scene.frames == 30, (lag, scene.frames)


def test_play_lag_ratio_leaves_indications_built_as_groups_alone():
    """Flash (its lines), Broadcast (its rings) and ShowPassingFlashWithThinningStrokeWidth (its
    flashes) are groups inside. Under play(..., lag_ratio=0.5) next to another animation they keep
    their timings and their run_time: when play re-timed groups, Flash's lines staggered, Broadcast
    was re-timed and the thinning flash went from 1 s to 2 s."""
    for name, make in (
        ("Flash", lambda: Flash(ORIGIN)),
        ("Broadcast", lambda: Broadcast(Dot(), n=3)),
        ("ShowPassingFlashWithThinningStrokeWidth", lambda: ShowPassingFlashWithThinningStrokeWidth(Circle(), n_segments=4)),
    ):
        built = make()
        timings, run_time = [(start, end) for _, start, end in built.anims_with_timings], built.get_run_time()
        scene = _quiet_scene()
        played = make()
        scene.play(played, FadeIn(Square()), lag_ratio=0.5)
        assert [(start, end) for _, start, end in played.anims_with_timings] == timings, f"{name}: re-timed"
        assert played.get_run_time() == run_time, f"{name}: run_time {run_time} -> {played.get_run_time()}"
        assert scene.frames == max(10, round(10 * run_time)), (name, scene.frames)


def test_play_lag_ratio_still_staggers_a_plain_animation():
    """Control, as ManimGL: on an animation that is not a group, play's lag_ratio is the stagger
    of its submobjects. FadeIn of three squares with play(..., lag_ratio=1): each square starts
    when the one before has finished; without it the three fade in together."""
    def first_frames(**play_kwargs):
        scene = _quiet_scene()
        squares = VGroup(*(Square(side_length=0.3).set_fill("#FFFFFF", 1).shift(k * RIGHT) for k in range(3)))
        rows = []
        scene.frame_hook = lambda s: rows.append([float(square.fill_rgba[:, 3].max()) for square in squares])
        scene.play(FadeIn(squares, rate_func=linear), run_time=3, **play_kwargs)
        return rows, [next(index for index, row in enumerate(rows) if row[k] > 0) for k in range(3)]

    rows, firsts = first_frames(lag_ratio=1.0)
    assert firsts[0] < firsts[1] < firsts[2], firsts
    assert rows[firsts[1]][0] == 1.0 and rows[firsts[2]][1] == 1.0, (firsts, rows)
    rows, firsts = first_frames()
    assert firsts[0] == firsts[1] == firsts[2], firsts


# ── matching transforms copy their parts in begin ─────────────────────────────


def _parts():
    source = VGroup(Square(side_length=0.6), Circle(radius=0.3).shift(RIGHT), Triangle().scale(0.3).shift(2 * RIGHT))
    target = VGroup(Circle(radius=0.3), Square(side_length=0.6).shift(RIGHT)).shift(2 * DOWN)
    return source, target


def test_transform_matching_shapes_copies_in_begin():
    """Built, then the source moves 3 left, then played: the morph starts
    from where the source IS (it started from where it was when built, the
    rule of the engine is snapshot in begin)."""
    scene = _quiet_scene()
    source, target = _parts()
    scene.add(source)
    morph = TransformMatchingShapes(source, target)
    scene.play(source.animate.shift(3 * LEFT))
    first = []
    scene.frame_hook = lambda s: first.append(np.array(morph.mobject.get_center())) if not first else None
    scene.play(morph)
    starts = [anim.starting_mobject for anim in morph.group.animations]
    assert np.allclose(starts[0].get_center(), source[0].get_center(), atol=1e-5)
    assert np.allclose(starts[1].get_center(), source[1].get_center(), atol=1e-5)
    assert scene.mobjects.count(target) == 1 and source not in scene.mobjects
    assert morph.mobject.submobjects == [anim.mobject for anim in morph.group.animations]


def test_transform_matching_inside_a_succession_sees_the_previous_turn():
    scene = _quiet_scene()
    source, target = _parts()
    scene.add(source)
    rows = []
    morph = TransformMatchingShapes(source, target)
    scene.frame_hook = lambda s: rows.append(_on_stage(s, morph.mobject))
    scene.play(Succession(ApplyMethod(source.shift, 3 * LEFT), morph), run_time=2)
    assert rows == [False] * 10 + [True] * 10
    start = morph.group.animations[0].starting_mobject
    assert np.allclose(start.get_center(), source[0].get_center(), atol=1e-5)
    assert np.allclose(source[0].get_center(), 3 * LEFT, atol=1e-5)
    assert scene.mobjects.count(target) == 1


def test_transform_matching_keeps_its_timings_under_play_lag_ratio():
    """Two matched shapes and one that fades: three animations of 1 s. A lag_ratio written by play
    leaves them together in 1 s, as ManimGL's TransformMatchingParts (a group) and as on ef2c00b,
    also once begin has rebuilt the copies; TransformMatchingShapes(..., lag_ratio=0.5) staggers
    them over 2 s."""
    morph = TransformMatchingShapes(*_parts())
    assert morph.run_time == 1.0 and len(morph.group.animations) == 3
    morph.update_rate_info(lag_ratio=0.5)
    assert morph.group.lag_ratio == 0.0 and morph.run_time == 1.0
    morph.begin()
    assert morph.group.lag_ratio == 0.0 and morph.group.max_end_time == 1.0
    morph.finish()
    assert TransformMatchingShapes(*_parts(), lag_ratio=0.5).run_time == 2.0


def test_transform_matching_begun_twice_keeps_its_copies():
    """begin, finish, begin again (a Succession driven back across its turn does it): the second
    begin copied the source the first one had hidden, so the copies came out transparent (fill
    alpha 0, 0 against 1, 1 on ef2c00b, which copied once). The copies of the first begin stay."""
    source = VGroup(Square(side_length=0.6).set_fill("#FFFFFF", 1), Circle(radius=0.3).set_fill("#FFFFFF", 1).shift(RIGHT))
    target = VGroup(Circle(radius=0.3).set_fill("#FFFFFF", 1), Square(side_length=0.6).set_fill("#FFFFFF", 1).shift(RIGHT))
    morph = TransformMatchingShapes(source, target.shift(2 * DOWN))
    morph.begin()
    copies = list(morph.mobject.submobjects)
    morph.interpolate(0.5)
    morph.finish()
    morph.begin()
    morph.interpolate(0.0)
    alphas = [float(copy.fill_rgba[:, 3].max()) for copy in morph.mobject.submobjects]
    assert alphas == [1.0, 1.0], alphas
    assert morph.mobject.submobjects == copies
    assert all(float(part.fill_rgba[:, 3].max()) == 0.0 for part in source), "the source stays hidden"


def test_a_subclass_with_its_own_animations_plays_them_as_built():
    """Control: a subclass that builds its Transforms itself and hands them
    to `_initialize` (the video kits' `Morph` does) keeps them, copies and
    all, as before: nothing is rebuilt in `begin`."""
    from janim import Transform, TransformMatchingTex as Base

    class OwnMorph(Base):
        def __init__(self, source, target, **kwargs):
            mine = [Transform(source[0].copy(), target[1].copy())]
            self.mine = mine[0]
            self._initialize(source, target, mine, [source[1]], [target[0]], kwargs, kwargs.get("rate_func", linear))

    scene = _quiet_scene()
    source, target = _parts()
    scene.add(source)
    morph = OwnMorph(source, target)
    built = morph.mine.mobject
    scene.play(source.animate.shift(3 * LEFT))
    scene.play(morph)
    assert morph.group.animations[0] is morph.mine and morph.mine.mobject is built
    assert np.allclose(morph.mine.starting_mobject.get_center(), ORIGIN, atol=1e-5), "copied when built"
    assert scene.mobjects.count(target) == 1



def test_transform_matching_tex_copies_in_begin():
    if not _require_latex():
        raise _Skip("latex/dvisvgm not installed")
    scene = _quiet_scene()
    source, target = Tex("a+b", isolate=["a", "b"]), Tex("b+a", isolate=["a", "b"]).shift(DOWN)
    scene.add(source)
    morph = TransformMatchingTex(source, target)
    scene.play(source.animate.shift(3 * LEFT))
    scene.play(morph)
    moved = {key: part for part in source.get_family() for key in part.get_keys()}
    for anim in morph.group.animations[:2]:
        start = anim.starting_mobject
        assert any(np.allclose(start.get_center(), part.get_center(), atol=1e-5) for part in moved.values()), start.get_center()
        assert float(start.get_center()[0]) < -2.0


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK   {name}")
            except _Skip as reason:
                print(f"SKIP {name}: {reason}")
            except AssertionError as error:
                failures += 1
                print(f"BAD  {name}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
