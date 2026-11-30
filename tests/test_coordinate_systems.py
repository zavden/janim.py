"""Axes, NumberPlane and the fields drawn over them.

Run it directly (`python tests/test_coordinate_systems.py`) or with pytest.
Nothing here opens the GPU. The expected numbers were measured on ManimGL
1.7.2 itself (the fork at b73d53ff, 2026-11-30) where the docstring says so.
"""
import sys

import numpy as np

from janim import Axes


def _span(rect):
    return float(rect.get_bottom()[1]), float(rect.get_top()[1])


# ------------------------------------------------------- Riemann rectangles


def test_riemann_rectangles_stand_on_the_axis_as_in_gl():
    """GL 1.7.2: f(x) = x - 1 on these axes gives the bottoms and tops below.

    Its rectangles are moved by DL when positive and by UL when negative: a
    positive one stands on the axis, a negative one hangs from it.
    """
    ax = Axes((-1.0, 5.0, 1.0), (-3.0, 5.0, 1.0), width=6.0, height=8.0)
    graph = ax.plot(lambda x: x - 1.0, x_range=(0.0, 4.0))
    rects = ax.get_riemann_rectangles(graph, x_range=(0.0, 4.0), dx=1.0)
    measured_on_gl = [(-2.0, -1.0), (-1.0, -1.0), (-1.0, 0.0), (-1.0, 1.0)]
    assert [bool(rect.positive) for rect in rects] == [False, False, True, True]
    for rect, (bottom, top) in zip(rects, measured_on_gl):
        assert np.allclose(_span(rect), (bottom, top), atol=1e-6), (_span(rect), (bottom, top))


def test_riemann_rectangles_follow_the_sign_on_moved_axes():
    ax = Axes((-4.0, 4.0, 1.0), (-2.0, 2.0, 1.0), width=7.0, height=3.0).shift((0.7, -0.4, 0.0))
    graph = ax.plot(np.sin, x_range=(-3.0, 3.0))
    rects = ax.get_riemann_rectangles(graph, x_range=(-3.0, 3.0), dx=0.5, input_sample_type="center")
    axis_y = float(ax.c2p(0.0, 0.0)[1])
    assert len(rects) == 12
    for rect, x0 in zip(rects, np.arange(-3.0, 3.0, 0.5)):
        sample = float(np.sin(x0 + 0.25))
        height = abs(float(ax.c2p(0.0, sample)[1]) - axis_y)
        bottom, top = _span(rect)
        assert np.isclose(top - bottom, height, atol=1e-5)
        if sample > 0:
            assert rect.positive and np.isclose(bottom, axis_y, atol=1e-5), (x0, bottom, axis_y)
        else:
            assert not rect.positive and np.isclose(top, axis_y, atol=1e-5), (x0, top, axis_y)
        assert np.isclose(float(rect.get_left()[0]), float(ax.c2p(x0, 0.0)[0]), atol=1e-5)


# ------------------------------------------------------------- update_graph


def _x_span(ax, graph):
    return ax.p2c(graph.points[0])[0], ax.p2c(graph.points[-1])[0]


def test_update_graph_keeps_the_graph_domain():
    ax = Axes((-5.0, 5.0, 1.0), (-1.0, 20.0, 1.0), width=10.0, height=6.0)
    graph = ax.plot(lambda x: x * x, x_range=(1.0, 4.0))
    ax.update_graph(graph, lambda x: 0.5 * x * x)
    assert np.allclose(_x_span(ax, graph), (1.0, 4.0), atol=1e-6), _x_span(ax, graph)
    assert np.isclose(ax.p2c(graph.points[-1])[1], 8.0, atol=1e-5)
    # the old workaround (x_range=g.x_range) gives the same points, bit for bit
    other = ax.plot(lambda x: x * x, x_range=(1.0, 4.0))
    ax.update_graph(other, lambda x: 0.5 * x * x, x_range=other.x_range)
    assert np.array_equal(graph.points, other.points)


def test_update_graph_without_a_domain_or_with_one_given():
    ax = Axes((-5.0, 5.0, 1.0), (-1.0, 20.0, 1.0), width=10.0, height=6.0)
    graph = ax.plot(lambda x: x * x, x_range=(1.0, 4.0))
    ax.update_graph(graph, lambda x: x, x_range=(-2.0, 3.0))
    assert np.allclose(_x_span(ax, graph), (-2.0, 3.0), atol=1e-6)
    # a hand-made path has no domain: it is laid over the whole axis, as before
    from janim import VMobject

    bare = VMobject().set_points_as_corners([ax.c2p(x, 0.0) for x in (0.0, 1.0, 2.0)])
    ax.update_graph(bare, lambda x: 1.0)
    assert np.allclose(_x_span(ax, bare), (-5.0, 5.0), atol=1e-6)


# ------------------------------------------------------- fields on a plane


def _rotation(coords):
    return (-coords[1], coords[0])


def test_fields_take_a_number_plane():
    """docs/3d.md: the supported coordinate systems are Axes, NumberPlane and ThreeDAxes."""
    from janim import NumberPlane, StreamLines, VectorField

    plane = NumberPlane((-3.0, 3.0, 1.0), (-2.0, 2.0, 1.0), width=7.0, height=4.5).shift((0.3, -0.2, 0.0))
    lines = StreamLines(_rotation, plane, solution_time=0.6, dt=0.1)
    through_axes = StreamLines(_rotation, plane.axes, solution_time=0.6, dt=0.1)
    assert len(lines.submobjects) == len(through_axes.submobjects) > 0
    for line, other in zip(lines.submobjects, through_axes.submobjects):
        assert np.array_equal(line.points, other.points)
        assert np.array_equal(line.stroke_rgba, other.stroke_rgba)
    for max_vect_len in (None, 0.8):
        field = VectorField(_rotation, plane, max_vect_len=max_vect_len)
        other = VectorField(_rotation, plane.axes, max_vect_len=max_vect_len)
        assert np.array_equal(field.points, other.points)
        assert np.array_equal(field.stroke_width, other.stroke_width)


def test_a_plane_answers_for_its_axes_after_a_copy():
    from janim import NumberPlane

    plane = NumberPlane((-3.0, 3.0, 1.0), (-2.0, 2.0, 1.0))
    assert plane.x_axis is plane.axes.x_axis and plane.y_axis is plane.axes.y_axis
    twin = plane.copy().shift((1.0, 0.5, 0.0))
    assert twin.x_axis is twin.axes.x_axis and twin.x_axis is not plane.x_axis
    assert np.allclose(twin.x_axis.n2p(0.0), plane.x_axis.n2p(0.0) + np.float32((1.0, 0.5, 0.0)))


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except Exception as error:  # an API that is missing fails as loudly as a wrong number
                failures += 1
                print(f"BAD {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
