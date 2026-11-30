"""Dashes and short flashes end clean: a collapsed head leaves the normal finite.

Run it directly (`python tests/test_dash_tips.py`) or with pytest.

`pointwise_become_partial` keeps the point count: with a > 0 every curve before the start
collapses onto the start. A dash of `DashedVMobject` and a `ShowPassingFlash` window begin
that way, so their first side has no length. `unit_normal_of` fell back on
`points[1] - points[0]` when the anchors enclose no area (one curve, or collinear anchors),
normalised that zero vector into NaN, and the NaN normal made every joint angle NaN: the
stroke shader drew blades at both tips (10 of the 15 dashes of `DashedVMobject(Square())`,
22 of 30 of a circle's, measured on ef2c00b, 2026-11-30). The fallback now reads the first
two segments that have length, the pair the same piece cut off by itself reads. ManimGL
1.7.2 never makes NaN there (its `normalize` turns a zero vector into zeros) but answers
DOWN, a normal in the plane of a flat path; the plane's own normal is what was meant.

The two `…_renders_as_the_piece_cut_off` tests render, and skip when no device can be
opened; the rest run without the GPU.
"""
import sys

import numpy as np

from janim import (
    Annulus, Circle, DashedVMobject, Line, RoundedRectangle, ShowPassingFlash, Square, Triangle, VMobject,
    WHITE, PI, RIGHT, render_frame,
)
from janim.backend.expanded import joint_angles_of, unit_normal_of
from janim.core.algebra import _normalize, norm


OUT = np.array((0, 0, 1), dtype=np.float32)


def partial(source, a, b):
    piece = source.copy()
    piece.pointwise_become_partial(source, a, b)
    return piece


def cut_off(piece):
    """`piece` without its collapsed curves: from the curve of the first segment with
    length to the curve of the last one, the piece as if it had been drawn by itself."""
    points = piece.points
    moving = np.flatnonzero((points[1:] - points[:-1]).any(axis=1))
    first, last = moving[0] // 2, moving[-1] // 2
    alone = piece.copy()
    alone.set_points(points[2 * first:2 * last + 3])
    return alone


def dashes():
    shapes = (
        Square(),
        Circle(),
        Triangle(),
        RoundedRectangle(),
        Annulus(),
        Square().rotate(PI / 2, RIGHT),       # a square standing in the xz plane
    )
    return [piece for shape in shapes for piece in DashedVMobject(shape, num_dashes=30).submobjects]


def test_every_dash_has_a_finite_normal_and_finite_joints():
    pieces = dashes()
    bad = [index for index, piece in enumerate(pieces) if not np.all(np.isfinite(unit_normal_of(piece)))]
    # before the fix: 126 of these 180 dashes had a NaN normal (ef2c00b)
    assert not bad, f"{len(bad)} of {len(pieces)} dashes with a NaN normal"
    for piece in pieces:
        assert np.all(np.isfinite(joint_angles_of(piece, unit_normal_of(piece))))


def test_a_dash_reads_the_normal_of_the_same_piece_cut_off():
    for piece in dashes():
        mine, alone = unit_normal_of(piece), unit_normal_of(cut_off(piece))
        assert np.array_equal(mine.view(np.uint32), alone.view(np.uint32)), (mine, alone)


def test_a_short_flash_has_a_finite_normal_all_the_way():
    for shape in (Square(), Circle(), Line(), Triangle()):
        flash = ShowPassingFlash(shape, time_width=0.1)
        flash.begin()
        for alpha in np.linspace(0, 1, 23):
            flash.interpolate(float(alpha))
            normal = unit_normal_of(flash.mobject)
            assert np.all(np.isfinite(normal)), (type(shape).__name__, alpha, normal)


def test_no_segment_with_length_is_no_plane():
    collapsed = partial(Circle(), 0, 0)                # a member Create has not reached yet
    assert np.array_equal(unit_normal_of(collapsed), OUT), unit_normal_of(collapsed)
    one = VMobject().set_points(np.array([(0, 0, 0), (1, 0, 0), (1, 0, 0)], dtype=np.float32))
    # one curve whose handle sits on its end: a single segment with length, no plane
    assert np.array_equal(unit_normal_of(one), OUT), unit_normal_of(one)


def test_a_curved_dash_keeps_the_turning_side():
    """A clockwise circle's dashes face -z, as the whole circle does (the area's sign)."""
    clockwise = Circle().flip(RIGHT)
    assert unit_normal_of(clockwise)[2] == -1
    for piece in DashedVMobject(clockwise, num_dashes=30).submobjects:
        assert unit_normal_of(piece)[2] == -1, unit_normal_of(piece)


def old_fallback(points):
    """The fallback as it was, for the paths it never got wrong."""
    first = _normalize((points[1] - points[0]).astype(np.float64))
    second = _normalize((points[2] - points[1]).astype(np.float64))
    cross = np.cross(first, second)
    length = norm(cross)
    if length < 1e-6:
        return OUT
    return (cross / length).astype(np.float32)


def test_paths_without_a_zero_side_keep_their_normal_bit_for_bit():
    """Negative control: a first and second side with length go the old way, unchanged."""
    curve = VMobject().set_points(np.array([(0, 0, 0), (1, 1, 0), (2, 0, 0)], dtype=np.float32))
    tilted = VMobject().set_points(np.array([(0, 0, 0), (1, 0, 1), (2, 1, 0)], dtype=np.float32))
    for path in (Line(), Line((0, 0, 0), (0, 0, 2)), curve, tilted, partial(Circle(), 0, 0.05)):
        assert np.array_equal(unit_normal_of(path).view(np.uint32), old_fallback(path.points).view(np.uint32))


def thick_dash(shape, index):
    piece = DashedVMobject(shape, num_dashes=15).submobjects[index]
    return piece.set_stroke(WHITE, width=40).set_fill(opacity=0)


def test_a_straight_dash_renders_as_the_piece_cut_off():
    """GPU: a dash with its head collapsed renders exactly as the same piece by itself."""
    dash = thick_dash(Square(side_length=5), 6)          # on the left side, collinear anchors
    try:
        reference = render_frame(cut_off(dash), resolution=(640, 360))
    except Exception as error:  # no device on this machine
        print(f"SKIP test_a_straight_dash_renders_as_the_piece_cut_off: {error}")
        return
    image = render_frame(dash, resolution=(640, 360))
    assert reference.any()
    # before the fix: blades at both tips (a few thousand pixels differ)
    assert np.array_equal(image, reference), int((image != reference).any(axis=-1).sum())


def test_a_curved_dash_renders_as_the_piece_cut_off():
    """GPU: the same for a dash inside one curve of a circle."""
    dash = thick_dash(Circle(radius=2.5), 4)
    try:
        reference = render_frame(cut_off(dash), resolution=(640, 360))
    except Exception as error:  # no device on this machine
        print(f"SKIP test_a_curved_dash_renders_as_the_piece_cut_off: {error}")
        return
    image = render_frame(dash, resolution=(640, 360))
    assert reference.any()
    assert np.array_equal(image, reference), int((image != reference).any(axis=-1).sum())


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
