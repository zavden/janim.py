"""What `set_z_index` orders: roots among roots, children inside their parent.

Run it directly (`python tests/test_z_index.py`) or with pytest.

This locks a DESIGN, not a fix: lowering a halo's z sends it under the grid too.
`set_z_index` is recursive, as in ManimGL and ManimCE, and the renderer sorts the ROOTS
by z, stably, whenever it draws: a root halo at z = -1 goes under every root at z = 0,
the grid added before it included. That is what CE does: CE 0.22.0, measured on itself
(2026-11-30, `extract_mobject_family_members(use_z_index=True)`), draws
[halo, grid, text]; ManimGL's post-WebGPU renderer (`Renderer.resolve`) sorts the same
flattened list. ManimGL 1.7, the version Janim ports, sorts only the roots, and only when
something is added (`scene.add`, scene.py:339-341 at 08c5586e), and it reads no child's z.
Measured on it (2026-12-05, its render groups): the halo lowered before `add` draws
[halo, grid, text], lowered after `add` it stays [grid, text, halo].

Where Janim departs from CE and post-WebGPU GL, on purpose: inside a root the sort is per
parent, so a child's z orders it among its SIBLINGS only. CE sorts one flattened list, so
a child at z = -1 also goes under the other roots ([halo, grid, text]) and a child at
z = +1 over them ([b, c, a]); Janim draws [grid, halo, text] and [b, a, c], and GL 1.7,
which ignores a child's z, draws [grid, halo, text] and [a, b, c]. The lessons c1_01/06
and c3_01/07 lift one child of a group this way.

No GPU (the draw order is read, nothing is drawn).
"""
import sys

from janim import Circle, Square, VGroup
from janim.backend.wgpu.render import draw_order


def _order(roots, names):
    return [names[id(member)] for root in draw_order(roots) for member in root._draw_family() if member.has_points()]


def test_a_lowered_root_goes_under_every_root():
    grid, text, halo = Square(), Circle(), Circle()
    names = {id(grid): "grid", id(text): "text", id(halo): "halo"}
    halo.set_z_index(-1)
    assert _order([grid, text, halo], names) == ["halo", "grid", "text"]    # CE: the same


def test_a_child_is_sorted_among_its_siblings():
    grid, text, halo = Square(), Circle(), Circle()
    names = {id(grid): "grid", id(text): "text", id(halo): "halo"}
    pair = VGroup(halo, text)
    halo.set_z_index(-1)
    assert _order([grid, pair], names) == ["grid", "halo", "text"]          # CE: halo, grid, text
    a, b, c = Square(), Square(), Square()
    names = {id(a): "a", id(b): "b", id(c): "c"}
    group = VGroup(a, b)
    a.set_z_index(1)
    assert _order([group, c], names) == ["b", "a", "c"]                     # CE: b, c, a


def test_set_z_index_is_recursive_and_stable():
    x, y, z = Square(), Square(), Square()
    names = {id(x): "x", id(y): "y", id(z): "z"}
    group = VGroup(x, y).set_z_index(-1)
    assert [member.z_index for member in (group, x, y)] == [-1.0, -1.0, -1.0]
    assert _order([z, group], names) == ["x", "y", "z"]                     # CE: the same
    y.set_z_index(0, recurse=False)
    assert _order([group], names) == ["x", "y"], "equal or higher z keeps insertion order"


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
