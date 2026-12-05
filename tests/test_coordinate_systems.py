"""Axes, NumberPlane and the fields drawn over them.

Run it directly (`python tests/test_coordinate_systems.py`) or with pytest.
Nothing here opens the GPU. Where a docstring says "GL 1.7.2", the expected
numbers were measured on 2026-11-30 on the owner's ManimGL fork, manimgl_3b1b
(github.com/zavden/manimgl_3b1b: upstream ManimGL fafa083 plus fixes), at its
commit b73d53ff. The ComplexPlane label corners were also measured on ManimGL
1.7 itself (08c5586e, the tree Janim ports).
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


# ------------------------------------------------ array forms of the maps


def _moved_axes():
    return Axes((-3.0, 5.0, 1.0), (-2.0, 4.0, 0.5), width=7.3, height=5.1).rotate(0.3).scale(1.7).shift((0.37, -1.21, 0.0))


def test_scalar_maps_keep_their_bits():
    """The scalar forms, measured on ef2c00b (before the array forms): the same float32 bits."""
    from janim import NumberLine, NumberPlane

    def bits(point):
        return np.asarray(point, dtype=np.float32).view(np.uint32).tolist()

    ax = _moved_axes()
    assert bits(ax.c2p(2.718281828459045, -1.25)) == [1080878057, 3226844034, 0]
    assert [float(value).hex() for value in ax.p2c(ax.c2p(2.718281828459045, -1.25))] == [
        "0x1.5bf0aa107eb9ep+1",
        "-0x1.3ffffbf30bd64p+0",
    ]
    plane = NumberPlane((-4.0, 4.0, 1.0), (-3.0, 3.0, 1.0), width=9.1, height=6.3).shift((0.11, 0.23, 0.0))
    assert bits(plane.n2p(-2.5 + 0.75j)) == [3224303043, 1065500016, 0]
    back = plane.p2n(plane.n2p(-2.5 + 0.75j))
    assert isinstance(back, complex) and (back.real.hex(), back.imag.hex()) == ("-0x1.400000e10e104p+1", "0x1.7ffffc30c30e0p-1")
    line = NumberLine((-2.0, 7.0, 1.0), width=8.3, include_tip=True).rotate(-0.7).shift((0.2, 0.9, 0.0))
    assert bits(line.n2p(0.3)) == [3215787806, 1074610238, 0]
    assert float(line.p2n(line.n2p(0.3))).hex() == "0x1.7c57d30e6c058p-2"
    assert isinstance(ax.p2c((1.0, 2.0, 0.0))[0], float)


def test_array_maps_are_the_scalar_maps_row_by_row():
    """ManimGL's array forms (n2p of shape s gives s + (3,), p2n of (..., 3) gives (...)), each row
    the same bits as the scalar call."""
    from janim import NumberLine, NumberPlane, ThreeDAxes

    xs = np.linspace(-4.0, 6.0, 41)
    ys = np.linspace(5.0, -3.0, 41) ** 3 / 25.0
    ax = _moved_axes()
    points = ax.c2p(xs, ys)
    assert points.shape == (41, 3) and points.dtype == np.float32
    assert np.array_equal(points, np.array([ax.c2p(float(x), float(y)) for x, y in zip(xs, ys)]))
    back_x, back_y = ax.p2c(points)
    assert np.array_equal(back_x, [ax.p2c(point)[0] for point in points])
    assert np.array_equal(back_y, [ax.p2c(point)[1] for point in points])
    assert ax.c2p(xs, 0.0).shape == (41, 3) and ax.c2p(1.0, list(ys[:4])).shape == (4, 3)

    line = NumberLine((-2.0, 7.0, 1.0), width=8.3, include_tip=True).rotate(-0.7)
    grid = line.n2p(xs[:40].reshape(5, 8))
    assert grid.shape == (5, 8, 3)
    assert np.array_equal(grid.reshape(-1, 3), np.array([line.n2p(float(x)) for x in xs[:40]]))
    assert line.p2n(grid).shape == (5, 8)
    assert np.array_equal(line.p2n(grid).ravel(), [line.p2n(point) for point in grid.reshape(-1, 3)])

    three = ThreeDAxes().rotate(0.4, axis=(1.0, 1.0, 0.0))
    zs = np.cos(xs)
    cube = three.c2p(xs, ys, zs)
    assert np.array_equal(cube, np.array([three.c2p(float(x), float(y), float(z)) for x, y, z in zip(xs, ys, zs)]))
    assert all(np.array_equal(axis, [three.p2c(point)[k] for point in cube]) for k, axis in enumerate(three.p2c(cube)))

    plane = NumberPlane((-4.0, 4.0, 1.0), (-3.0, 3.0, 1.0)).shift((0.1, 0.2, 0.0))
    numbers = xs + 1j * ys
    on_plane = plane.n2p(numbers)
    assert np.array_equal(on_plane, np.array([plane.n2p(complex(z)) for z in numbers]))
    assert plane.n2p(list(numbers[:3])).shape == (3, 3)
    back = plane.p2n(on_plane)
    assert back.dtype == np.complex128 and np.array_equal(back, [plane.p2n(point) for point in on_plane])


def test_array_points_need_three_components():
    ax = _moved_axes()
    for bad in (np.zeros((4, 2)), [[0.0, 1.0]]):
        try:
            ax.p2c(bad)
        except ValueError:
            continue
        raise AssertionError(f"p2c accepted points of shape {np.shape(bad)}")


# ------------------------------------------------- a plane answers as Axes


def test_a_number_plane_answers_the_axes_api():
    """GL's NumberPlane is an Axes: plot, the unit sizes and the graph helpers live on it."""
    from janim import NumberPlane

    plane = NumberPlane((-4.0, 4.0, 1.0), (-3.0, 3.0, 1.0), width=10.0, height=6.0).shift((0.4, -0.3, 0.0))
    assert plane.get_x_unit_size() == 1.25 and plane.get_y_unit_size() == 1.0
    assert plane.x_range == (-4.0, 4.0, 1.0) and plane.y_range == (-3.0, 3.0, 1.0)
    assert plane.get_x_axis() is plane.axes.x_axis and plane.get_y_axis() is plane.axes.y_axis

    def parabola(x):
        return 0.25 * x * x - 1.0

    graph = plane.plot(parabola, x_range=(-3.0, 3.0), color="#58C4DD")
    assert np.array_equal(graph.points, plane.axes.plot(parabola, x_range=(-3.0, 3.0)).points)
    assert np.array_equal(plane.get_graph(parabola).points, plane.axes.get_graph(parabola).points)
    assert np.array_equal(plane.i2gp(1.5, graph), plane.axes.c2p(1.5, parabola(1.5)))
    assert np.array_equal(plane.get_area(graph, -1.0, 2.0).points, plane.axes.get_area(graph, -1.0, 2.0).points)
    rects = plane.get_riemann_rectangles(graph, x_range=(-2.0, 2.0), dx=1.0)
    assert [bool(rect.positive) for rect in rects] == [False, False, False, False]
    assert np.array_equal(plane.get_v_line(1.0, 2.0).points, plane.axes.get_v_line(1.0, 2.0).points)
    plane.update_graph(graph, lambda x: -parabola(x))
    assert np.allclose(plane.p2c(graph.points[-1]), (3.0, -1.25), atol=1e-5)


def test_coordinate_labels_sit_where_gl_puts_them():
    """GL 1.7.2, NumberPlane((-3, 3, 1), (-2, 2, 1)).add_coordinate_labels(): -3..3 on x and
    -2..2 on y without 0, each down-left of its point, SMALL_BUFF away (GL's label "-1" on x has
    its top at -0.100 and its right edge at -1.100)."""
    from janim import Axes, NumberPlane

    plane = NumberPlane((-3.0, 3.0, 1.0), (-2.0, 2.0, 1.0))
    labels = plane.add_coordinate_labels()
    assert labels is plane.coordinate_labels and len(labels) == 2
    assert [label.get_value() for label in labels[0]] == [-3.0, -2.0, -1.0, 1.0, 2.0, 3.0]
    assert [label.get_value() for label in labels[1]] == [-2.0, -1.0, 1.0, 2.0]
    family = plane.get_family()
    for group, axis in zip(labels, (plane.x_axis, plane.y_axis)):
        for label in group:
            corner = label.get_corner((1, 1, 0))
            assert np.allclose(corner[:2], axis.n2p(label.get_value())[:2] - 0.1, atol=1e-5), (label.get_value(), corner)
            assert label in family
    # Axes keep their own config: under the x ticks and left of the y ticks, 0.25 away, the
    # digits (not the minus sign) under the tick
    ax = Axes((-3.0, 3.0, 1.0), (-2.0, 2.0, 1.0))
    x_labels, y_labels = ax.add_coordinate_labels()
    minus_one = x_labels[2]
    assert minus_one.get_value() == -1.0 and len(minus_one) == 2
    assert np.isclose(float(minus_one.get_top()[1]), -0.25, atol=1e-5)
    assert abs(float(minus_one[1].get_center()[0]) + 1.0) < abs(float(minus_one.get_center()[0]) + 1.0)
    assert np.isclose(float(y_labels[0].get_right()[0]), -0.25, atol=1e-5)


def test_complex_plane_labels_are_complex_numbers():
    """GL 1.7.2, ComplexPlane((-2, 2, 1), (-2, 2, 1)): the default numbers are
    [-1, 0, 1, 2, -1j, 1j, 2j], the labels are added to the plane, and "1i" reads "i".

    Every label, "i" and "-i" included, has its upper-right corner 0.1 left of
    and below its point: measured on GL 1.7 (08c5586e), "i" ends at right edge
    -0.100 and top +0.900, "-i" at right edge -0.100 and top -1.100. GL's
    move_to(center) after removing the "1" moves nothing, because its center
    is a view of the bounding box that follows the remove.
    """
    from janim import ComplexPlane, NumberPlane

    plane = ComplexPlane((-2.0, 2.0, 1.0), (-2.0, 2.0, 1.0))
    assert isinstance(plane, NumberPlane) and plane.get_unit_size() == 1.0
    assert plane.get_default_coordinate_values() == [-1.0, 0.0, 1.0, 2.0, -1j, 1j, 2j]
    assert plane.get_default_coordinate_values(skip_first=False)[0] == -2.0
    assert plane.add_coordinate_labels() is plane
    labels = plane.coordinate_labels
    assert labels in plane.submobjects and len(labels) == 7
    glyphs = [len(label.submobjects) for label in labels]
    assert glyphs == [2, 1, 1, 1, 2, 1, 2], glyphs          # "-1" "0" "1" "2" "-i" "i" "2i"
    for label, z in zip(labels, plane.get_default_coordinate_values()):
        point = plane.n2p(z)
        corner = label.get_corner((1, 1, 0))
        assert np.allclose(corner[:2], point[:2] - 0.1, atol=1e-5), (z, corner)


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
