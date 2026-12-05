"""A path refuses an even point count on the line that sets it.

Run it directly (`python tests/test_path_point_count.py`) or with pytest. No GPU.

A path is anchor, handle, anchor, …: 2k + 1 points for k curves, or none (ManimGL 1.7.2
asserts it in `VMobject.set_points`). An even count used to pass and burst at the first
frame inside `backend/expanded.py` (`ValueError: operands could not be broadcast…`,
`IndexError`), far from the line that set it (ef2c00b, 2026-11-30). `set_points` (and
`append_points`, and `VMobject(points=…)`) now raise a `ValueError` on that line; the draw
names the mobject when an even count was written past it (`m.points = …`). The engine's
own builders only ever make odd counts; a point cloud is not a path and takes any count.

`arc_length_table` (`Create(by_length=True)`) counts the curves as the renderer does,
`(n - 1) // 2`, not `n // 2`.
"""
import sys

import numpy as np

from janim import DotCloud, Line, Sphere, Square, VMobject, WHITE, RIGHT
from janim.animation.creation import arc_length_table
from janim.backend.expanded import DEFER, expanded_data


def refused(build):
    """`build()` must raise the even-count ValueError (anything else is a failure)."""
    try:
        build()
    except ValueError as error:
        assert "2k + 1" in str(error), error
        return
    except Exception as error:  # the old failure modes, deep in the renderer
        raise AssertionError(f"{type(error).__name__}: {error}") from None
    raise AssertionError("an even point count was accepted")


def even_path_drawn(points):
    return expanded_data(VMobject().set_points(points).set_stroke(WHITE, width=4), joints=DEFER)


def test_an_even_point_count_is_refused_where_it_is_set():
    four = np.array([(0, 0, 0), (1, 0, 0), (2, 0, 0), (2, 1, 0)], dtype=np.float32)
    refused(lambda: even_path_drawn(four))
    refused(lambda: even_path_drawn([(0, 0, 0), (1, 0, 0)]))
    refused(lambda: VMobject(points=np.zeros((4, 3), dtype=np.float32)))
    refused(lambda: Line().append_points([(3, 0, 0)]))
    # two pieces stacked with their junction twice: 3 + 3 points
    refused(lambda: VMobject().set_points(np.vstack([Line().get_points(), Line(RIGHT, 3 * RIGHT).get_points()])))


def test_odd_and_empty_counts_are_accepted():
    for count in (0, 1, 3, 5, 9):
        assert len(VMobject().set_points(np.zeros((count, 3), dtype=np.float32)).points) == count
    assert len(Line().append_points([(2, 1, 0), (3, 0, 0)]).points) == 5
    # a point cloud is not a path: any count
    assert len(DotCloud(np.zeros((4, 3), dtype=np.float32)).points) == 4


def test_rows_of_two_are_refused_not_reshaped():
    """Rows that are not (x, y, z) are refused by the entries that used to reshape them in
    silence: three 2-D corners (0, 0), (1, 0), (1, 1) became two points (0, 0, 1), (0, 1, 1),
    a line nobody drew, as a DotCloud's (n, 2) array did until e9bb08a. A flat list of coordinates,
    one bare point and rows of whole points still go."""
    xy = np.array([(0, 0), (1, 0), (1, 1)], dtype=np.float32)
    mesh = Sphere(resolution=(3, 2))
    assert len(mesh.points) % 2 == 0
    for name, call in (
        ("set_points_as_corners", lambda: VMobject().set_points_as_corners(xy)),
        ("append_points", lambda: Line().append_points(xy)),
        ("add_subpath", lambda: Line().add_subpath(np.zeros((6, 2)))),
        ("set_anchors_and_handles", lambda: VMobject().set_anchors_and_handles(xy, np.zeros((3, 1)))),
        ("Surface.set_points", lambda: mesh.set_points(np.zeros((3 * len(mesh.points) // 2, 2)))),
    ):
        try:
            call()
        except ValueError as error:
            assert "(x, y, z)" in str(error), (name, str(error))
        else:
            raise AssertionError(f"{name}: rows of two were reshaped into points")
    corners = VMobject().set_points_as_corners([0, 0, 0, 1, 0, 0, 1, 1, 0])
    assert np.array_equal(corners.points[[0, 2, 4]], [(0, 0, 0), (1, 0, 0), (1, 1, 0)])
    assert len(Line().append_points([(2, 0, 0), (3, 0, 0)]).points) == 5
    pairs = np.array([(0, 0, 0, 1, 0, 0), (1, 1, 0, 0, 1, 0)], dtype=np.float32)
    assert len(VMobject().set_points_as_corners(pairs).points) == 7, "rows of two whole points"


def test_an_even_count_written_past_set_points_names_the_mobject_at_draw():
    line = Line().set_stroke(WHITE, width=4)
    line.points = np.zeros((4, 3), dtype=np.float32)
    try:
        expanded_data(line, joints=DEFER)
    except ValueError as error:
        assert "Line" in str(error) and "2k + 1" in str(error), error
        return
    except Exception as error:
        raise AssertionError(f"{type(error).__name__}: {error}") from None
    raise AssertionError("an even point count was drawn")


def test_arc_length_table_counts_the_curves_its_points_have():
    """`(n - 1) // 2` curves, as the renderer counts them: a trailing handle adds none."""
    points = Square().points
    with_handle = np.vstack([points, points[-1:] + np.float32(0.5)])
    try:
        table = arc_length_table(with_handle)
    except Exception as error:
        raise AssertionError(f"{type(error).__name__}: {error}") from None
    assert np.array_equal(table, arc_length_table(points))
    assert len(arc_length_table(np.zeros((0, 3)))) == 1 and len(arc_length_table(np.zeros((1, 3)))) == 1


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except Exception as error:  # against an older engine some fail by raising
                failures += 1
                print(f"BAD {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
