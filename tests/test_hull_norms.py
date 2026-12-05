"""ConvexHull3D measures single vectors without BLAS.

Run it directly (`python tests/test_hull_norms.py`) or with pytest. No GPU.

`np.linalg.norm` of a 1-D array is `sqrt(x.dot(x))`, and that dot goes to
BLAS, whose order and use of FMA depend on the machine: the same kind of
one-ulp difference that picked another seed for a cube when the heights were
`@` (fixed on 2026-11-22). The seed heights were still divided by such a
norm. The hull now measures one vector as Janim.jl's `_hull_norm` does,
sqrt((x·x + y·y) + z·z).

Whether the two lengths agree is a property of the machine, not of Janim:
OpenBLAS (DYNAMIC_ARCH) picks its kernel by CPU. On the Ryzen 5 5600G (Zen 3)
where the change was written (numpy 2.4.6, scipy-openblas) they agreed on
180 000 random, lattice and cross-product vectors (2026-11-30); on a Ryzen 7
9700X (Zen 5, AVX-512), with the same numpy, 424 of the 4000 vectors below
differ by an ulp (2026-12-05). That difference is the reason the hull keeps
away from BLAS, so no test asserts it either way: run as a script, the suite
prints how many differ on the machine it runs on, as information. The faces
below were taken on ef2c00b, before the change, on the 5600G, and the hull
gives them on both machines.
"""
import sys

import numpy as np

CUBE = [(x, y, z) for x in (-1.0, 1.0) for y in (-1.0, 1.0) for z in (-1.0, 1.0)]
LATTICE = [(x, y, z) for x in (-1.0, 0.0, 1.0) for y in (-1.0, 0.0, 1.0) for z in (-1.0, 0.0, 1.0)]


def _rotated(points, angle_z=0.3, angle_x=0.7, shift=(0.25, -0.5, 1.0)):
    c, s = np.cos(angle_z), np.sin(angle_z)
    rz = np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))
    c, s = np.cos(angle_x), np.sin(angle_x)
    rx = np.array(((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c)))
    rotation = rx @ rz
    pts = np.asarray(points, dtype=np.float64)
    out = np.empty_like(pts)
    for k in range(3):
        out[:, k] = (pts[:, 0] * rotation[k, 0] + pts[:, 1] * rotation[k, 1]) + pts[:, 2] * rotation[k, 2]
    return out + np.asarray(shift)


# Faces taken from ef2c00b, before the change, on the 5600G (2026-11-30).
EXPECTED = {
    "cube": [(0, 1, 2), (7, 2, 3), (2, 1, 3), (1, 7, 3), (1, 0, 4), (0, 2, 4), (7, 1, 5), (1, 4, 5), (4, 7, 5), (2, 7, 6), (7, 4, 6), (4, 2, 6)],
    "lattice": [
        (0, 2, 6), (6, 2, 5), (2, 26, 5), (26, 6, 7), (6, 5, 7), (5, 26, 8), (26, 7, 8), (7, 5, 8), (2, 0, 9), (0, 6, 9),
        (2, 9, 10), (26, 2, 11), (2, 10, 11), (9, 6, 12), (6, 26, 15), (12, 6, 15), (10, 9, 18), (11, 10, 18), (9, 12, 18),
        (12, 15, 18), (11, 18, 19), (18, 26, 19), (26, 11, 20), (11, 19, 20), (19, 26, 20), (26, 18, 21), (18, 15, 21),
        (15, 26, 24), (26, 21, 24), (21, 15, 24),
    ],
    "rotated cube": [(0, 1, 2), (7, 2, 3), (2, 1, 3), (1, 7, 3), (1, 0, 4), (0, 2, 4), (7, 1, 5), (1, 4, 5), (4, 7, 5), (2, 7, 6), (7, 4, 6), (4, 2, 6)],
    "rotated lattice": [
        (0, 18, 2), (18, 0, 3), (0, 2, 3), (3, 2, 4), (2, 26, 5), (4, 2, 5), (18, 3, 6), (3, 4, 6), (4, 5, 6), (26, 6, 7),
        (6, 5, 7), (5, 26, 8), (26, 7, 8), (7, 5, 8), (26, 2, 11), (2, 18, 11), (18, 6, 15), (6, 26, 15), (18, 26, 19),
        (11, 18, 19), (26, 11, 20), (11, 19, 20), (19, 26, 20), (26, 18, 21), (18, 15, 21), (15, 26, 24), (26, 21, 24),
        (21, 15, 24),
    ],
    "random": [
        (19, 35, 8), (19, 4, 13), (4, 14, 13), (14, 12, 13), (8, 35, 15), (14, 4, 17), (4, 19, 17), (19, 8, 17), (13, 12, 18),
        (19, 13, 18), (15, 35, 25), (14, 15, 25), (25, 35, 26), (8, 15, 28), (15, 14, 28), (14, 17, 28), (17, 8, 28),
        (18, 12, 31), (24, 18, 31), (12, 14, 31), (14, 25, 31), (25, 26, 31), (35, 19, 36), (24, 31, 39), (31, 26, 39),
        (19, 18, 39), (36, 19, 39), (18, 24, 39), (26, 35, 39), (35, 36, 39),
    ],
}


def _faces(points):
    from janim.core.hull3d import convex_hull_triangles

    return [tuple(int(i) for i in face) for face in convex_hull_triangles(points)]


def _cases():
    rng = np.random.default_rng(5)
    return {
        "cube": CUBE,
        "lattice": LATTICE,
        "rotated cube": _rotated(CUBE),
        "rotated lattice": _rotated(LATTICE, 1.1, -0.4, (3.0, 2.0, -1.0)),
        "random": rng.normal(size=(40, 3)),
    }


class _NoVectorNorm:
    """`np.linalg.norm` that refuses the 1-D (BLAS) form and passes the row form through."""

    def __init__(self):
        self.original = np.linalg.norm

    def __call__(self, x, ord=None, axis=None, keepdims=False):
        if axis is None and np.ndim(x) == 1:
            raise AssertionError("np.linalg.norm of a single vector (BLAS's dot) reached the hull")
        return self.original(x, ord=ord, axis=axis, keepdims=keepdims)


def test_the_hull_takes_no_single_vector_norm_from_blas():
    guard = _NoVectorNorm()
    np.linalg.norm = guard
    try:
        for name, points in _cases().items():
            _faces(points)
    finally:
        np.linalg.norm = guard.original


def test_the_faces_did_not_move():
    for name, points in _cases().items():
        assert _faces(points) == EXPECTED[name], (name, _faces(points))


def _lengths_that_differ_from_blas():
    """How many written-out lengths differ from BLAS's here: information about the
    machine (0 on the 5600G, 424 of 4000 on the 9700X), not a property of Janim."""
    rng = np.random.default_rng(9)
    vectors = np.concatenate((rng.normal(size=(2000, 3)), np.cross(rng.normal(size=(2000, 3)), rng.normal(size=(2000, 3)))))
    written_out = np.sqrt((vectors[:, 0] * vectors[:, 0] + vectors[:, 1] * vectors[:, 1]) + vectors[:, 2] * vectors[:, 2])
    differ = sum(1 for v, length in zip(vectors, written_out) if length != np.linalg.norm(v))
    return differ, len(vectors)


def test_degenerate_inputs_still_raise():
    from janim.core.hull3d import convex_hull_triangles

    for points, words in (
        ([(0, 0, 0)] * 4, "coincide"),
        ([(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)], "collinear"),
        ([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)], "coplanar"),
    ):
        try:
            convex_hull_triangles(points)
        except ValueError as error:
            assert words in str(error), error
        else:
            raise AssertionError(f"{words} points were accepted")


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
    differ, total = _lengths_that_differ_from_blas()
    print(f"INFO {differ} of {total} single-vector lengths differ from BLAS's np.linalg.norm on this machine")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
