"""Composed animations in time: a Succession's turns, each begun (and its
mobject brought on stage) when it comes.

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
    Circle,
    Dot,
    FadeIn,
    FadeOut,
    LaggedStart,
    LaggedStartMap,
    Scene,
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


# ── Succession (E17) ──────────────────────────────────────────────────────────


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
