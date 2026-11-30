"""The order of a family decides what lies on top.

Run it directly (`python tests/test_draw_order.py`) or with pytest.

The renderer draws the consecutive VMobjects of one root that share a batch key as
one RUN. Up to 2026-11-30 a run drew every fill and then every stroke, so the stroke of
an earlier member covered the fill of a later one: `VGroup(text.copy().set_stroke(BLACK,
10), text)`, the halo of ManimGL scenes, turned the text black (ENGINE_FINDINGS E1).
ManimGL (the fork at b73d53ff, 1.7.2 + fixes, measured 2026-11-30) draws a group member
by member: a later member lies over everything of an earlier one. A run now does the
same and stays one draw for its strokes wherever no fill follows a stroke.

The first tests read the order of a run's draws without the GPU; the rest render and
compare pixels, and SKIP when no device can be opened. Every image is compared with the
same members drawn as separate roots, the order nobody disputes.
"""
import sys
from types import SimpleNamespace

import numpy as np

from janim import BLACK, BLUE, LEFT, RED, RIGHT, WHITE, Square, Text, VGroup, render_frame

SIZE = (640, 360)


def record(members):
    """A run record by hand: (curves, fill, stroke) per member, laid out one after another."""
    offsets, counts = [], []
    n = 0
    for curves, _, _ in members:
        offsets.append(n)
        counts.append(3 * curves)
        n += 3 * curves
    return SimpleNamespace(
        base=30,
        n=n,
        offsets=offsets,
        counts=counts,
        fills=[fill for _, fill, _ in members],
        strokes=[stroke for _, _, stroke in members],
    )


def draws(members, *, depth=False):
    """The run's draws as (kind, first curve, curves) — the curves are numbered in the arena."""
    from janim.backend.wgpu.render import run_commands

    commands = run_commands(record(members), 0, depth, 6, True, "stencil", "cover", None)
    return [(c.kind + ("_z" if c.z_pass else ""), c.first, c.instances) for c in commands]


def old_draws(members):
    """What a run drew before: every fill, then one stroke over the whole run."""
    rec = record(members)
    result = []
    for offset, count, fill in zip(rec.offsets, rec.counts, rec.fills):
        if fill and count:
            result += [("stencil", (rec.base + offset) // 3, count // 3), ("cover", (rec.base + offset) // 3, count // 3)]
    if any(rec.strokes):
        result.append(("stroke", rec.base // 3, rec.n // 3))
    return result


def test_text_and_planes_keep_their_draws():
    """Fills alone, strokes alone, fills then lines: the commands of before, one stroke draw."""
    glyphs = [(5, True, False), (7, True, False), (3, True, False)]
    lines = [(1, False, True)] * 40
    shapes_then_lines = [(4, True, True), (1, False, True), (1, False, True)]
    for members in (glyphs, lines, shapes_then_lines, glyphs + lines):
        assert draws(members) == old_draws(members), members
    assert [kind for kind, _, _ in draws(lines)] == ["stroke"]


def test_a_fill_after_a_stroke_cuts_the_stroke_draw():
    members = [(4, True, True), (4, True, True), (2, False, True), (2, False, True), (4, True, False)]
    # member by member; the two line members share the draw of the stroke before them
    assert draws(members) == [
        ("stencil", 10, 4), ("cover", 10, 4), ("stroke", 10, 4),
        ("stencil", 14, 4), ("cover", 14, 4), ("stroke", 14, 8),
        ("stencil", 22, 4), ("cover", 22, 4),
    ]
    assert draws(members) != old_draws(members)
    # a run that opens with a stroked member without curves (a point): no empty draw
    assert draws([(0, False, True), (4, True, False)]) == [("stencil", 10, 4), ("cover", 10, 4)]



def test_a_depth_tested_member_keeps_fill_prepass_stroke():
    assert draws([(4, True, True)], depth=True) == [
        ("stencil", 10, 4), ("cover", 10, 4), ("stroke_z", 10, 4), ("stroke", 10, 4),
    ]
    assert draws([(4, True, True)], depth=True) == old_draws([(4, True, True)])[:2] + [("stroke_z", 10, 4), ("stroke", 10, 4)]



# --- GPU --------------------------------------------------------------------------


def frame(*mobjects):
    return render_frame(list(mobjects), resolution=SIZE)


def gpu_ready(name):
    try:
        frame(Square())
    except Exception as error:  # no device on this machine
        print(f"SKIP {name}: {error}")
        return False
    return True


def overlapping():
    """A: blue, thick white stroke; B: red, no stroke, over A's right side and its stroke."""
    a = Square(3).set_fill(BLUE, 1).set_stroke(WHITE, 40).shift(LEFT)
    b = Square(3).set_fill(RED, 1).set_stroke(width=0).shift(RIGHT)
    return a, b


def pixel(image, x, y):
    """The pixel at scene point (x, y) of a 640x360 frame (8 units high)."""
    scale = SIZE[1] / 8
    return image[int((4 - y) * scale), int((x + SIZE[0] / scale / 2) * scale)]


def same(image, reference):
    assert reference.any()
    differ = int((image != reference).any(axis=-1).sum())
    assert differ == 0, f"{differ} pixels differ"


def test_a_later_fill_lies_over_an_earlier_stroke():
    if not gpu_ready("test_a_later_fill_lies_over_an_earlier_stroke"):
        return
    a, b = overlapping()
    image = frame(VGroup(a, b))
    # A's right edge runs through B: B's red lies over A's white stroke (before: white)
    assert tuple(pixel(image, 0.5, 0.0)) == tuple(pixel(frame(b.copy()), 0.5, 0.0)), pixel(image, 0.5, 0.0)
    same(image, frame(a.copy(), b.copy()))


def test_a_grouped_halo_leaves_its_text_white():
    if not gpu_ready("test_a_grouped_halo_leaves_its_text_white"):
        return
    text = Text("halo", size=1.5).set_fill(WHITE, 1).set_stroke(width=0)
    halo = text.copy().set_fill(BLACK, 1).set_stroke(BLACK, 12)
    image = frame(VGroup(halo, text))
    inside = np.all(frame(text.copy()) == 255, axis=-1)
    assert inside.sum() > 1000
    white = int(np.all(image[inside] == 255, axis=-1).sum())
    assert white == int(inside.sum()), f"{white} of {int(inside.sum())} glyph pixels stay white"
    same(image, frame(halo.copy(), text.copy()))


def test_the_old_workarounds_draw_what_the_plain_group_draws():
    """A halo in a run of its own (another shading or joint key) or as its own root."""
    if not gpu_ready("test_the_old_workarounds_draw_what_the_plain_group_draws"):
        return
    a, b = overlapping()
    plain = frame(VGroup(a, b))
    same(frame(a.copy(), b.copy()), plain)
    same(frame(VGroup(a.copy().set_shading(0, 0, 1e-6), b.copy())), plain)







def test_mutations_between_frames():
    """One render VM across frames, as a scene uses it: its run, command and bundle caches
    must follow a stroke that appears, children that swap, fills that fade to nothing and
    back, and a frame replayed as a bundle."""
    if not gpu_ready("test_mutations_between_frames"):
        return
    from janim.backend.wgpu.render import _SHARED_VMS

    a, b = overlapping()
    a.set_stroke(width=0)
    group = VGroup(a, b)
    same(frame(group), frame(a.copy(), b.copy()))
    a.set_stroke(WHITE, 40)                                   # a stroke from 0 to 40
    reference = frame(a.copy(), b.copy())
    stats = _SHARED_VMS[(*SIZE, 0)].stats
    replays = stats.bundle_replays
    frames = [frame(group) for _ in range(3)]                 # the 2nd builds a bundle, the 3rd replays it
    assert stats.bundle_replays == replays + 2, stats.bundle_replays - replays
    for image in frames:
        same(image, reference)
    group.set_submobjects([b, a])                             # the children swap
    same(frame(group), frame(b.copy(), a.copy()))
    group.set_submobjects([a, b])
    b.set_fill(opacity=0)                                     # the later fill fades to nothing
    same(frame(group), frame(a.copy(), b.copy()))
    b.set_fill(opacity=1)
    same(frame(group), frame(a.copy(), b.copy()))


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except Exception as error:  # a missing name on an older engine is a failure too
                failures += 1
                print(f"BAD {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
