"""A Gaussian in scene units is the same blur at every resolution, past the 63-pixel kernel too.

The blur pass carries 64 weights: radius 63, so ceil(3σ) ≤ 63 means σ ≤ 21 px. Up
to ef2c00b a wider σ was truncated there with a warning, and the blur's reach in
scene units SHRANK as the resolution grew: `Blur(0.3)` is 18 px at 854 wide (whole)
and 54 px at 2560 (cut at a third of its width), `Bloom()`'s 4σ level is past the
kernel at every size. Now a σ that fits takes the same two passes as before, to the
bit, and a wider one is a tent of 2s − 1 px followed by the Gaussian sampled every
s px — two passes that fit the kernel and give the Gaussian back.

Numbers: the edge profile is compared with the analytic Gaussian Φ(x / σ) at
854×480, 1280×720, 1920×1080 and 2560×1440 on radv (2026-11-30). The kernel's own
3σ truncation costs ≤ 0.32 of an 8-bit level and the alpha readback rounds to ½,
hence the 1.5-level tolerance; the truncated kernels of ef2c00b missed by 2.4 to
100 levels.
"""

from math import erf, sqrt
import sys
import warnings

import numpy as np

from janim import Bloom, Blur, Camera, Circle, DirectionalBlur, Layer, Rectangle, Sharpen
from janim.backend import setup_compositor, setup_render_vm

SIZES = ((854, 480), (1280, 720), (1920, 1080), (2560, 1440))
FW, FH = 8.0 * 16 / 9, 8.0


def _white(mob):
    return mob.set_fill("#FFFFFF", 1).set_stroke(width=0)


def _phi(x, sigma):
    return 0.5 * (1.0 + np.vectorize(erf)(x / (sigma * sqrt(2.0))))


_TRUNCATED = []          # every gaussian-kernel-radius-limit warning raised while rendering


def _channels(width, height, layers, channel=3):
    """One channel (alpha by default) of read_layer_rgba for each layer, as float."""
    camera = Camera(width=width, height=height)
    with setup_render_vm(width, height) as rv, setup_compositor(rv) as cg:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", RuntimeWarning)
            images = [cg.read_layer_rgba(layer, camera)[:, :, channel].astype(np.float64) for layer in layers]
    _TRUNCATED.extend(str(w.message) for w in caught if "radius-limit" in str(w.message))
    return images


def _alpha(width, height, layers):
    return _channels(width, height, layers)


def _no_truncation():
    found, _TRUNCATED[:] = list(_TRUNCATED), []
    assert not found, found[0]


def _edge_error(profile, coordinates, sigma):
    """max |profile − 255·Φ(x/σ)| over ±3σ, in 8-bit levels."""
    near = np.abs(coordinates) <= 3 * sigma
    return np.abs(profile[near] - 255 * _phi(coordinates[near], sigma)).max()


def _check_edges(effect_for, sigma):
    """A half plane past x = 0 and one past y = 0, blurred, against Φ at every size."""
    errors = []
    for width, height in SIZES:
        ppu = width / FW
        right = _white(Rectangle(width=FW, height=FH + 2)).move_to((FW / 2, 0, 0))
        top = _white(Rectangle(width=FW + 2, height=FH)).move_to((0, FH / 2, 0))
        across, up = _alpha(width, height, [Layer(right, effects=[effect_for(0)]), Layer(top, effects=[effect_for(1)])])
        xs = (np.arange(width) + 0.5 - width / 2) / ppu
        ys = (np.arange(height) + 0.5 - height / 2) * FH / height     # read_layer_rgba: the bottom row first
        errors.append((width, _edge_error(across[height // 2], xs, sigma), _edge_error(up[:, width // 3], ys, sigma)))
    return errors


def test_blur_matches_the_gaussian_at_every_size():
    for sigma in (0.3, 0.6):
        for width, error_x, error_y in _check_edges(lambda axis: Blur(sigma), sigma):
            assert error_x <= 1.5 and error_y <= 1.5, (sigma, width, error_x, error_y)
    _no_truncation()


def test_directional_blur_matches_the_gaussian_at_every_size():
    sigma = 0.45
    for width, error_x, error_y in _check_edges(lambda axis: DirectionalBlur(sigma, axis * np.pi / 2), sigma):
        assert error_x <= 1.5 and error_y <= 1.5, (width, error_x, error_y)
    _no_truncation()


def test_blur_in_pixels_past_the_kernel():
    """in_pixels=True: σ = 40 px at 854×480, half again past the kernel."""
    width, height = SIZES[0]
    right = _white(Rectangle(width=FW, height=FH + 2)).move_to((FW / 2, 0, 0))
    (image,) = _alpha(width, height, [Layer(right, effects=[Blur(40.0, in_pixels=True)])])
    columns = np.arange(width) + 0.5 - width / 2
    assert _edge_error(image[height // 2], columns, 40.0) <= 1.5, _edge_error(image[height // 2], columns, 40.0)
    _no_truncation()


def test_bloom_reaches_as_far_at_every_size():
    """Bloom()'s default sigma 0.15 puts its 4σ level past the kernel at every size; its halo,
    read in scene units, is the same at 854 and at 2560 wide."""
    profiles = []
    for width, height in (SIZES[0], SIZES[3]):
        ppu = width / FW
        disc = _white(Circle(radius=0.3))
        (image,) = _alpha(width, height, [Layer(disc, effects=[Bloom(threshold=0.0, intensity=1.0)])])
        xs = (np.arange(width) + 0.5 - width / 2) / ppu
        profiles.append(np.interp(np.linspace(0.6, 3.0, 49), xs, image[height // 2]))
    assert profiles[0].max() > 20                         # there IS a halo out there
    assert np.abs(profiles[0] - profiles[1]).max() <= 2.0, np.abs(profiles[0] - profiles[1]).max()
    _no_truncation()


def test_sharpen_undershoot_is_as_wide_at_every_size():
    """Sharpen(0.6, sigma=0.3) on a grey | white edge: the dark undershoot on the grey side, read in
    scene units, is the same at 854 and 2560 wide (σ = 18 and 54 px)."""
    profiles = []
    for width, height in (SIZES[0], SIZES[3]):
        ppu = width / FW
        grey = Rectangle(width=FW / 2 + 1, height=FH + 2).set_fill("#4D4D4D", 1).set_stroke(width=0)
        white = _white(Rectangle(width=FW / 2 + 1, height=FH + 2))
        grey.move_to((-FW / 4 - 0.5, 0, 0))
        white.move_to((FW / 4 + 0.5, 0, 0))
        (red,) = _channels(width, height, [Layer(grey, white, effects=[Sharpen(0.6, sigma=0.3)])], channel=0)
        xs = (np.arange(width) + 0.5 - width / 2) / ppu
        profiles.append(np.interp(np.linspace(-1.2, -0.05, 47), xs, red[height // 2]))
    assert profiles[0].min() < 0.8 * 0x4D                  # there IS an undershoot
    assert np.abs(profiles[0] - profiles[1]).max() <= 3.0, np.abs(profiles[0] - profiles[1]).max()
    _no_truncation()


def test_wide_blur_stays_on_its_side_of_the_camera_edge():
    """The edge contract of test_compositor_edges with σ past the kernel (25.2 px at 256 wide): a
    full-height strip 36 px into the frame, blurred, reaches neither the other half nor below
    Φ(35.5 / 25.2) at the edge column (the edge texel is repeated outside, as a fitting blur does)."""
    width, height = 256, 144
    sigma = 1.4 * width / FW
    for side in (-1, 1):
        tile = _white(Rectangle(width=4, height=FH + 2)).move_to((side * FW / 2, 0, 0))
        (alpha,) = _alpha(width, height, [Layer(tile, effects=[Blur(1.4)])])
        opposite = np.hsplit(alpha, 2)[1 if side < 0 else 0]
        assert not opposite.any(), side
        edge = alpha[height // 2, 0 if side < 0 else -1]
        assert abs(edge - 255 * _phi(np.array([35.5]), sigma)[0]) <= 2.0, edge
    _no_truncation()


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
