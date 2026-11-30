"""Effects with a place or a direction follow the SCENE's axes in every route.

A Scene draws its layers with every texture holding the picture top row first
(`flip_y=True`); `render_composition`'s default and `read_layer_rgba` hold it
bottom row first. Up to ef2c00b the effects were written for the second order
only, so in a Scene `RadialBlur(center_point=(3, 2))` stayed sharp at (3, −2),
`DirectionalBlur`/`Wave` acted at −angle, the VHS head-switch band tore the TOP
of the picture and a positive `CRT.roll` moved it up. Each check reads pixels
in BOTH routes (both return top-down RGB) at 640×360, on a radv GPU.
"""

from math import pi
import sys

import numpy as np

from janim import (
    CRT,
    VHS,
    Camera,
    Circle,
    Composition,
    DirectionalBlur,
    Layer,
    RadialBlur,
    Rectangle,
    Scene,
    VGroup,
    Wave,
    apply_effect,
    effect_shader,
    render_frame,
)
from janim.backend import render_composition, setup_compositor, setup_render_vm

W, H = 640, 360
FW, FH = 8.0 * 16 / 9, 8.0
PPU = W / FW
ROUTES = (("scene", True), ("direct", False))


def _row_col(x, y):
    """A scene point → (row, column) of a top-down image."""
    return int(round(H / 2 - y * PPU - 0.5)), int(round(W / 2 + x * PPU - 0.5))


def _renders(*layers):
    """The grey levels of one composition through the two routes, both top-down."""
    camera = Camera(width=W, height=H)
    result = {}
    with setup_render_vm(W, H) as rv, setup_compositor(rv) as cg:
        for name, flip_y in ROUTES:
            comp = Composition(*layers, background=(0, 0, 0, 1))
            pixels = render_composition(comp, camera, rv=rv, cg=cg, flip_y=flip_y)
            result[name] = pixels.astype(np.float64).mean(axis=2)
    return result


def _white(mob):
    return mob.set_fill("#FFFFFF", 1).set_stroke(width=0)


def _dot_lattice():
    group = VGroup()
    for x in np.arange(-6.5, 6.6, 0.5):
        for y in np.arange(-3.5, 3.6, 0.5):
            group.add(_white(Circle(radius=0.05)).move_to((x, y, 0)))
    return group


def _peak(image, x, y, r=8):
    row, col = _row_col(x, y)
    return image[row - r:row + r, col - r:col + r].max()


def test_radial_blur_is_sharp_at_its_centre_point():
    for name, image in _renders(Layer(_dot_lattice(), effects=[RadialBlur(0.5, center_point=(3.0, 2.0))])).items():
        assert _peak(image, 3, 2) >= 250, (name, _peak(image, 3, 2))       # the dot at the centre stays whole
        assert _peak(image, 3, -2) <= 200, (name, _peak(image, 3, -2))     # its mirror image is smeared


def test_radial_blur_centre_in_a_scene_render():
    class Centre(Scene):
        def construct(self):
            self.use_composition(
                Composition(
                    Layer(_dot_lattice(), effects=[RadialBlur(0.5, center_point=(3.0, 2.0))]),
                    background=(0, 0, 0, 1),
                ),
            )
            self.wait(0.1)

    image = render_frame(Centre, 0.0, resolution=(W, H)).astype(np.float64).mean(axis=2)
    assert _peak(image, 3, 2) >= 250 and _peak(image, 3, -2) <= 200, (_peak(image, 3, 2), _peak(image, 3, -2))


def _principal_angle(image):
    rows, cols = np.nonzero(image > 2)
    weight = image[rows, cols]
    xs = (cols + 0.5 - W / 2) / PPU
    ys = (H / 2 - rows - 0.5) / PPU
    xs, ys = xs - np.average(xs, weights=weight), ys - np.average(ys, weights=weight)
    values, vectors = np.linalg.eigh(np.cov(np.vstack([xs, ys]), aweights=weight))
    axis = vectors[:, np.argmax(values)]
    return np.degrees(np.arctan2(axis[1], axis[0])) % 180


def test_directional_blur_smears_along_its_angle():
    for degrees in (30.0, 45.0, 120.0):
        dot = _white(Circle(radius=0.05))
        for name, image in _renders(Layer(dot, effects=[DirectionalBlur(0.3, degrees * pi / 180)])).items():
            assert abs(_principal_angle(image) - degrees) < 2.0, (name, degrees, _principal_angle(image))


def _centres(image, positions, *, vertical):
    """The bar's centre at each y (a vertical bar: its x) or at each x (a horizontal bar: its y)."""
    centres = []
    for p in positions:
        if vertical:
            row, _ = _row_col(0, p)
            hits = np.nonzero(image[row] > 128)[0]
            centres.append((hits.mean() + 0.5 - W / 2) / PPU)
        else:
            _, col = _row_col(p, 0)
            hits = np.nonzero(image[:, col] > 128)[0]
            centres.append((H / 2 - hits.mean() - 0.5) / PPU)
    return np.array(centres)


def test_wave_is_the_same_picture_in_both_routes():
    for angle, phase in ((pi / 2, 0.0), (pi / 3, 1.0), (0.0, 0.5)):
        vertical = angle != 0.0
        bar = _white(Rectangle(width=0.2, height=7.0) if vertical else Rectangle(width=13.0, height=0.2))
        renders = _renders(Layer(bar, effects=[Wave(amplitude=0.4, wavelength=4.0, angle=angle, phase=phase)]))
        positions = np.linspace(-3.0, 3.0, 13) if vertical else np.linspace(-6.0, 6.0, 25)
        scene = _centres(renders["scene"], positions, vertical=vertical)
        direct = _centres(renders["direct"], positions, vertical=vertical)
        assert np.abs(scene - direct).max() <= 1.5 / PPU, (angle, scene, direct)


def test_wave_travels_along_its_angle():
    """angle π/2 travels UP from the picture's bottom edge: at y = −3 (a quarter wavelength above
    it) the phase is π/2 and the vertical bar shows displaced by the full amplitude, to +x."""
    bar = _white(Rectangle(width=0.2, height=7.0))
    for name, image in _renders(Layer(bar, effects=[Wave(amplitude=0.4, wavelength=4.0, angle=pi / 2)])).items():
        assert np.abs(_centres(image, [-3.0, -1.0], vertical=True) - (0.4, -0.4)).max() < 0.05, name


def test_vhs_head_switch_tears_the_bottom_of_the_picture():
    stripes = VGroup(*[_white(Rectangle(width=0.25, height=FH)).move_to((x, 0, 0)) for x in np.arange(-6.75, 7.0, 0.5)])
    clean = _renders(Layer(stripes))
    vhs = VHS(intensity=1.0, seed=1, rate=1, chroma_bleed=0.0, jitter=0.0, noise=0.0, head_switch=0.2)
    torn = _renders(Layer(stripes, effects=[vhs]))
    for name, _ in ROUTES:
        rows = np.nonzero(np.abs(torn[name] - clean[name]).max(axis=1) > 8)[0]
        assert len(rows) > 0.1 * H, (name, len(rows))
        assert rows.min() >= 0.8 * H - 1, (name, rows.min(), rows.max())     # top-down: the bottom fifth


def test_crt_positive_roll_moves_the_picture_down():
    roll = CRT(intensity=1.0, scanlines=0.0, scan_depth=0.0, mask=0.0, curvature=0.0, vignette=0.0, roll=0.1)
    bar = _white(Rectangle(width=FW, height=0.5)).move_to((0, 1.0, 0))
    for name, image in _renders(Layer(bar, effects=[roll])).items():
        rows = np.nonzero(image[:, W // 2] > 128)[0]
        middle = (H / 2 - (rows.min() + rows.max() + 1) / 2) / PPU
        assert abs(middle - (1.0 - 0.1 * FH)) < 0.05, (name, middle)       # a tenth of the frame down
    # the dark sync bar: the picture's bottom rows, drawn just above the seam at y = 4 − 0.8
    full = _white(Rectangle(width=FW + 1, height=FH + 1))
    for name, image in _renders(Layer(full, effects=[roll])).items():
        rows = np.nonzero(image[:, W // 2] < 200)[0]
        ys = (H / 2 - rows - 0.5) / PPU
        assert len(rows) and ys.min() > 3.2 - 0.05 and ys.max() < 3.2 + 0.02 * FH + 0.05, (name, ys)


class _UpperHalf:
    """A custom effect that keeps the UPPER half of the picture, written with the upright uv."""


def test_custom_effect_upright_uv():
    effect_shader(
        "test_upper_half",
        """
        @fragment
        fn fs_test_upper_half(in: QuadOut) -> @location(0) vec4<f32> {
            let up = janim_upright_uv(in.uv);
            let c = sample_a(janim_texture_uv(up));          // the round trip lands on the same texel
            return select(vec4<f32>(0.0), c, up.y > 0.5);
        }
        """,
    )

    @apply_effect.register(_UpperHalf)
    def _apply(effect, cg, source):
        return cg._quad("test_upper_half", cg._scratch(source), source)

    full = _white(Rectangle(width=FW + 1, height=FH + 1))
    for name, image in _renders(Layer(full, effects=[_UpperHalf()])).items():
        assert image[: H // 2 - 1].min() == 255 and image[H // 2 + 1:].max() == 0, name


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK   {name}")
            except Exception as error:  # noqa: BLE001 — the report names every failure
                failures += 1
                print(f"BAD  {name}: {type(error).__name__}: {str(error)[:300]}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
