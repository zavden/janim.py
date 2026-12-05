"""A DotCloud answers the style verbs, reveals point by point and refuses points it cannot hold.

Run it directly (`python tests/test_dot_cloud.py`) or with pytest.

Until 2026-11-30 a cloud took `set_fill`, `set_stroke` and the gradients in silence and
changed nothing (its colours live in `rgba`, the verbs wrote the empty `fill_rgba` of a
vector shape), `get_color()` raised IndexError, `ShowCreation` showed it whole from the
first frame (only paths were cut), an (n, 2) array was reshaped into 2n / 3 points that
were never there, and an empty cloud filled later forgot the colour and radius it was
given (grey 0.05 dots).

What the reference does, measured on 2026-11-30 on the owner's ManimGL fork, manimgl_3b1b
(github.com/zavden/manimgl_3b1b: upstream ManimGL fafa083 plus fixes):
`pointwise_become_partial(start, 0, 0.5)` on 10 points keeps 5 (by index);
`set_color_by_gradient(RED, YELLOW)` on 3 points gives #FC6255, a mix, #FFFF00 by index;
`get_color()` is the first point's; a (3, 2) array raises ValueError; `DotCloud(color=RED,
radius=0.2)` filled with 2 points draws them red at radius 0.2; a cloud has no `set_fill`
or `set_stroke` at all. Janim keeps the count during a reveal (the hidden points go to
opacity 0), because updaters run during animations here and write the arrays in place.

No GPU.
"""
import sys

import numpy as np

from janim import (
    RED,
    YELLOW,
    BLACK,
    DotCloud,
    FadeInFromPoint,
    GlowDots,
    Group,
    RIGHT,
    ShowCreation,
    Square,
    Uncreate,
    color_gradient,
)


def _line_cloud(n=10, **kwargs):
    xs = np.linspace(-3.0, 3.0, n)
    return DotCloud(np.stack([xs, np.zeros(n), np.zeros(n)], axis=1), **kwargs)


def _shown(cloud):
    return np.flatnonzero(cloud.rgba[:, 3] > 0).tolist()


def test_show_creation_reveals_points_in_array_order():
    cloud = _line_cloud(10, opacity=0.8)
    cloud.radii[:] = np.linspace(0.05, 0.14, 10)
    radii = cloud.radii.copy()
    animation = ShowCreation(cloud)
    animation.begin()
    animation.interpolate(0.5)
    assert _shown(cloud) == [0, 1, 2, 3, 4], f"half-way it should show the first 5 points (GL), shows {_shown(cloud)}"
    assert len(cloud.points) == 10, "the count must not change during the reveal"
    assert np.allclose(cloud.rgba[:5, 3], 0.8) and np.allclose(cloud.radii, radii), "shown points keep their style"
    animation.interpolate(0.0)
    assert _shown(cloud) == [], "at alpha 0 nothing is shown"
    animation.finish()
    assert _shown(cloud) == list(range(10)) and np.allclose(cloud.rgba[:, 3], 0.8), "it ends whole, at its opacity"


def test_uncreate_hides_and_leaves_the_cloud_whole():
    cloud = _line_cloud(8)
    animation = Uncreate(cloud)
    animation.begin()
    animation.interpolate(0.25)
    shown = _shown(cloud)
    assert 0 < len(shown) < 8 and shown == list(range(len(shown))), f"Uncreate hides from the end: {shown}"
    animation.finish()
    assert _shown(cloud) == list(range(8)), "a remover hands back the cloud it was given"


def test_reveal_survives_an_updater_writing_in_place():
    cloud = _line_cloud(6)

    def drift(mob, dt):
        mob.points[:, 1] += np.float32(dt)                 # in place, the full count: what the skills do
        mob.note_changed_data()

    cloud.add_updater(drift)
    animation = ShowCreation(cloud)
    animation.begin()
    for k in range(10):
        animation.interpolate((k + 0.5) / 10)
        cloud.update(0.1)
    animation.finish()
    assert len(cloud.points) == 6 and len(cloud.rgba) == 6 and len(cloud.radii) == 6


def test_set_fill_paints_the_dots():
    cloud = _line_cloud(4, color=YELLOW)
    cloud.set_fill(RED, opacity=0.5)
    assert np.allclose(cloud.rgba, np.tile([0.988, 0.384, 0.333, 0.5], (4, 1)), atol=2e-3), cloud.rgba[0]
    cloud.set_fill(opacity=0.25)
    assert np.allclose(cloud.rgba[:, 3], 0.25) and cloud.get_color() == RED, "an opacity alone keeps the colour"


def test_set_stroke_refuses_a_visible_outline():
    cloud = _line_cloud(4)
    before = cloud.rgba.copy()
    for call in (
        lambda: cloud.set_stroke(RED, width=4),
        lambda: cloud.set_stroke(width=2),
        lambda: cloud.set_stroke(RED),
        lambda: cloud.set_style(stroke_color=RED, stroke_width=3),
    ):
        try:
            call()
        except TypeError as error:
            assert "no stroke" in str(error), str(error)
        else:
            raise AssertionError("a visible outline on a cloud must raise, not be ignored")
    # what the fades and generic helpers send: nothing visible, accepted, nothing changes
    cloud.set_stroke(opacity=0).set_stroke(width=0).set_stroke(BLACK, width=0, opacity=0)
    assert np.array_equal(cloud.rgba, before)
    # a GROUP passes the stroke to its vector members and does not trip on the cloud
    Group(Square(), cloud).set_stroke(RED, width=4)


def test_fade_from_a_point_starts_invisible():
    cloud = _line_cloud(5, opacity=0.9)
    animation = FadeInFromPoint(cloud, (0.0, 2.0, 0.0))
    animation.begin()
    animation.interpolate(0.0)
    assert np.allclose(cloud.rgba[:, 3], 0.0), f"the start state is invisible, got {cloud.rgba[:, 3]}"
    animation.finish()
    assert np.allclose(cloud.rgba[:, 3], 0.9)


def test_gradients_run_along_the_points():
    cloud = _line_cloud(3, opacity=0.6)
    cloud.set_color_by_gradient(RED, YELLOW)
    assert np.allclose(cloud.rgba[:, :3], color_gradient([RED, YELLOW], 3)[:, :3]), f"rows {cloud.rgba[:, :3].round(3).tolist()}"
    assert cloud.get_color() == RED and np.allclose(cloud.rgba[2, :3], (1.0, 1.0, 0.0)), "by index, as GL"
    assert np.allclose(cloud.rgba[:, 3], 0.6), "each point keeps its opacity"
    other = _line_cloud(3).set_fill_by_gradient(RED, YELLOW)
    assert np.allclose(other.rgba[:, :3], cloud.rgba[:, :3]), "the fill of a dot is its colour"
    try:
        cloud.set_stroke_by_gradient(RED, YELLOW)
    except TypeError:
        pass
    else:
        raise AssertionError("a stroke gradient on a cloud must raise")


def test_a_gradient_with_a_direction_goes_by_position():
    """`direction=` (the mobjects' option, 2026-11-30) colours a cloud by where each point
    lies, not by its index: three points given right-to-left still run RED → YELLOW from
    left to right, mixed linearly by channel as along any direction (ManimGL master's
    and ManimCE's ramp), so the middle point is the channels' mean, not the squares'."""
    cloud = DotCloud(np.array([(1.0, 0.0, 0.0), (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0)]))
    cloud.set_color_by_gradient(RED, YELLOW, direction=RIGHT)
    ends = color_gradient([RED, YELLOW], 3, by="channels")[:, :3]
    assert np.allclose(cloud.rgba[0, :3], ends[2]), f"right point {cloud.rgba[0, :3].round(3).tolist()}"
    assert np.allclose(cloud.rgba[2, :3], ends[0]), f"left point {cloud.rgba[2, :3].round(3).tolist()}"
    assert np.allclose(cloud.rgba[1, :3], ends[1]), f"middle point {cloud.rgba[1, :3].round(3).tolist()}"
    squares = color_gradient([RED, YELLOW], 3)[1, :3]
    assert np.abs(cloud.rgba[1, :3] - squares).max() > 0.05, "the middle point mixed the squares"
    by_fill = DotCloud(cloud.points.copy()).set_fill_by_gradient(RED, YELLOW, direction=RIGHT)
    assert np.array_equal(by_fill.rgba, cloud.rgba)
    try:
        cloud.set_color_by_gradient(RED, YELLOW, direction=(0, 0, 0))
    except ValueError:
        pass
    else:
        raise AssertionError("a zero direction must raise")


def test_get_color_reads_the_first_point():
    cloud = _line_cloud(3, color=YELLOW)
    cloud.rgba[0, :3] = (1.0, 0.0, 0.0)
    assert cloud.get_color() == "#FF0000" and cloud.get_fill_color() == "#FF0000"
    assert GlowDots(color=RED).get_color() == RED, "an empty cloud answers the colour it was given"
    assert Square().match_color(cloud).get_fill_color() == "#FF0000"


def test_a_cloud_answers_that_it_has_no_stroke():
    """A cloud has no outline, and its stroke getters say so (width 0, opacity 0, its own
    colour) instead of raising IndexError on a cloud with points (they read the empty
    stroke_rgba of a vector shape). So match_style(cloud) works: the fill takes the cloud's
    colour, the outline goes, even for a shape with as many points as the cloud."""
    cloud = _line_cloud(9, color=YELLOW)
    cloud.rgba[0, :3] = (1.0, 0.0, 0.0)
    assert (cloud.get_stroke_width(), cloud.get_stroke_opacity(), cloud.get_stroke_color()) == (0.0, 0.0, "#FF0000")
    square = Square().set_stroke(RED, 4)
    assert len(square.points) == len(cloud.points)
    square.match_style(cloud)
    assert square.get_fill_color() == "#FF0000" and square.get_stroke_width() == 0.0, (square.get_fill_color(), square.get_stroke_width())


def test_points_must_be_rows_of_xyz():
    for bad in (np.zeros((3, 2)), np.zeros((4, 2)), np.zeros(10)):
        try:
            DotCloud(bad)
        except ValueError as error:
            assert "a z first" in str(error), str(error)
        else:
            raise AssertionError(f"DotCloud(array of shape {bad.shape}) must raise, not reshape")
    cloud = _line_cloud(4)
    try:
        cloud.set_points(np.zeros((3, 2)))
    except ValueError:
        pass
    else:
        raise AssertionError("set_points((3, 2)) must raise, not reshape into 2 points")
    assert len(cloud.points) == 4, "a refused call changes nothing"
    assert len(DotCloud((1.0, 2.0, 0.0)).points) == 1, "one bare point is still one point"
    assert len(DotCloud().points) == 0 and len(DotCloud([]).points) == 0


def test_points_are_read_as_every_path_entry_reads_them():
    """A cloud reads its points by `point_rows`, the rule of every path entry (27cfa43): a
    flat list of coordinates and rows of (x, y, z) pairs are points, as on ef2c00b and as
    `set_points_as_corners` takes them; only rows whose width is not a multiple of 3 raise."""
    from janim import VMobject

    flat = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0]
    rows = np.array(flat, dtype=np.float32).reshape(3, 3)
    assert np.array_equal(DotCloud(flat).points, rows), DotCloud(flat).points
    assert np.array_equal(DotCloud(flat).points, VMobject().set_points_as_corners(flat).points[::2]), "one rule"
    assert DotCloud(np.zeros(30)).points.shape == (10, 3)
    pairs = np.arange(12, dtype=np.float32).reshape(2, 6)
    assert np.array_equal(DotCloud(pairs).points, pairs.reshape(4, 3))
    cloud = _line_cloud(2, color=RED, radius=0.2)
    cloud.set_points(flat)
    assert cloud.points.shape == (3, 3) and np.allclose(cloud.radii, 0.2) and cloud.get_color() == RED
    assert len(DotCloud([(0, 0, 0)]).append_points(flat).points) == 4


def test_match_style_onto_a_cloud_takes_colour_and_opacity():
    """GL's Mobject.match_style, which a GL cloud uses, is set_color(other.get_color()) and
    set_opacity(other.get_opacity()): the fill's colour and opacity if `other` has a fill,
    its outline's if not. Measured on GL 1.7 (08c5586e) onto a white cloud of radius 0.1:
    Square().set_fill(RED, 0.5) gives #FC6255 at 0.5, Square().set_stroke(GREEN,
    opacity=0.25) gives GREEN at 0.25, a cloud of RED at 0.3 gives RED at 0.3, and the
    radii stay. A cloud has no outline, so nothing else comes along, and nothing raises
    (on acc84d5 the square's width 4 reached set_stroke, which refuses it)."""
    from janim import GREEN, WHITE, color_to_rgba

    def white():
        return _line_cloud(3, color=WHITE, radius=0.1)

    for other, color, opacity in (
        (Square().set_fill(RED, 0.5), RED, 0.5),
        (Square().set_stroke(GREEN, opacity=0.25), GREEN, 0.25),
        (_line_cloud(3, color=RED, opacity=0.3), RED, 0.3),
    ):
        cloud = white().match_style(other)
        expected = np.tile(color_to_rgba(color, opacity), (3, 1))
        assert np.allclose(cloud.rgba, expected, atol=1e-6), (color, cloud.rgba[0])
        assert np.allclose(cloud.radii, 0.1) and cloud.get_stroke_width() == 0.0
    # an empty cloud takes the style for the points it gets later
    empty = DotCloud().match_style(Square().set_fill(RED, 0.5))
    empty.set_points(np.zeros((2, 3)))
    assert empty.get_color() == RED and np.allclose(empty.rgba[:, 3], 0.5)


def test_empty_cloud_keeps_the_style_it_was_given():
    cloud = DotCloud(color=RED, radius=0.2, opacity=0.5)
    cloud.set_points([(0, 0, 0), (1, 0, 0)])
    assert np.allclose(cloud.radii, 0.2), f"radius {cloud.radii}"
    assert np.allclose(cloud.rgba, np.tile([0.988, 0.384, 0.333, 0.5], (2, 1)), atol=2e-3), cloud.rgba
    later = DotCloud().set_color(YELLOW, opacity=0.7).set_radius(0.1)
    later.set_points(np.zeros((3, 3)))
    assert later.get_color() == YELLOW and np.allclose(later.rgba[:, 3], 0.7) and np.allclose(later.radii, 0.1)
    # a cloud WITH points still refits from its last row, as before
    grown = DotCloud([(0, 0, 0)], color=RED, radius=0.3)
    grown.rgba[0, :3] = (0.0, 0.0, 1.0)
    grown.set_points(np.zeros((3, 3)))
    assert np.allclose(grown.rgba[:, :3], (0.0, 0.0, 1.0)) and np.allclose(grown.radii, 0.3)


def test_become_takes_the_style_of_points_to_come():
    """`become` copies points, radii and colours; the style an EMPTY cloud refills from
    (`default_fill_rgba`, `default_radius`, new on 2026-11-30) has to come along, or a
    cloud emptied after `become`/`restore` would refill with the style it had before."""
    cloud = DotCloud(color=RED, radius=0.2)
    cloud.become(DotCloud(color=YELLOW, radius=0.05, opacity=0.5))
    cloud.set_points([(0, 0, 0), (1, 0, 0)])
    assert cloud.get_color() == YELLOW, cloud.get_color()
    assert np.allclose(cloud.rgba[:, 3], 0.5) and np.allclose(cloud.radii, 0.05), (cloud.rgba, cloud.radii)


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
