"""Recorded effect passes."""

from functools import singledispatch
import math
import warnings

import numpy as np

from janim.constants import FRAME_HEIGHT, FRAME_WIDTH
from janim.core.colorspace import color_to_rgba, srgb_to_linear
from janim.core.compositor_types import gaussian_weights
from janim.core.effects_types import (
    Bloom,
    Blur,
    BoxBlur,
    ChromaticAberration,
    ColorAdjust,
    CRT,
    DirectionalBlur,
    Dof,
    EdgeDetect,
    Glitch,
    Grain,
    Pixelate,
    RadialBlur,
    Sharpen,
    VHS,
    Vignette,
    Wave,
    _noise_seed,
)
from .uniforms import quad_params


def _clip(value):
    return min(max(value, 0), 1)


def _one(cg, entry, source, *, f0=(), f1=(), i0=(), weights=None):
    return cg._quad(
        entry,
        cg._scratch(source),
        source,
        params=quad_params(f0=f0, f1=f1, i0=i0, w=() if weights is None else weights),
    )


# The blur pass reads 64 weights (quad.wgsl): radius 63, so a Gaussian fits it while
# ceil(3σ) ≤ 63, σ ≤ 21 px; gaussian_weights cuts a wider one there.
_KERNEL_RADIUS = 63


def _fits(sigma):
    return math.ceil(3 * float(sigma)) <= _KERNEL_RADIUS


def _wide_kernels(sigma):
    """A Gaussian of `sigma` px past the kernel as two kernels that fit it, or None past ~1300 px.

    A tent of 2s − 1 px (two boxes of s), then the Gaussian of σs = √(σ² − (s² − 1)/6) / s
    sampled every s px: the tent makes the strided samples their linear interpolation, so the
    pair is the Gaussian of σ px to 0.3 of an 8-bit level on an edge — what the 3σ truncation
    of every kernel here costs — at any σ. The odd s nearest √(3σ) costs the fewest taps; s
    shrinks while σs < 4 px, where the interpolation would show (over 0.7 % of the curve).
    """
    s = max(3, 2 * round((math.sqrt(3 * sigma) - 1) / 2) + 1)
    while s > 3 and sigma * sigma - (s * s - 1) / 6 < 16 * s * s:
        s -= 2
    while not _fits(math.sqrt(sigma * sigma - (s * s - 1) / 6) / s):
        s += 2
    if s - 1 > _KERNEL_RADIUS:
        return None
    tent = np.array([(s - j) / (s * s) for j in range(s)], dtype=np.float32)
    return s, (s - 1, tent), gaussian_weights(math.sqrt(sigma * sigma - (s * s - 1) / 6) / s)


def _pass(cg, destination, source, step, kernel):
    radius, weights = kernel
    return cg._quad("blur", destination, source, params=quad_params(f0=step, i0=(radius,), w=weights))


def _gaussian_hv(cg, current, sigma):
    """The separable Gaussian of `sigma` px written back into `current`, as `_blur_hv` does.

    A σ that fits the kernel takes `_blur_hv` itself, the same passes to the bit; a wider one
    takes the pair of `_wide_kernels` on each axis, so a σ in scene units is the same blur at
    every resolution instead of one cut at 63 px.
    """
    if _fits(sigma):
        return cg._blur_hv(current, *gaussian_weights(sigma))
    wide = _wide_kernels(sigma)
    if wide is None:                                    # two Gaussians of σ/√2 are one of σ
        half = sigma / math.sqrt(2)
        return _gaussian_hv(cg, _gaussian_hv(cg, current, half), half)
    s, tent, gauss = wide
    for step in ((1 / cg.width, 0.0), (0.0, 1 / cg.height)):
        temporary = cg._scratch(current)
        _pass(cg, temporary, current, step, tent)
        _pass(cg, current, temporary, (s * step[0], s * step[1]), gauss)
    return current


def _gaussian_to(cg, source, sigma):
    """The Gaussian of `source` into another slot, `source` kept (Sharpen's blurred copy)."""
    if _fits(sigma):
        return cg._blur_to(source, *gaussian_weights(sigma))
    with cg._keep(source):
        return _gaussian_hv(cg, cg._quad("copy", cg._scratch(source), source), sigma)


def _gaussian_1d(cg, source, sigma, step):
    """A one-dimensional Gaussian of `sigma` px along `step` (uv per pixel) into a new slot."""
    if _fits(sigma):
        radius, weights = gaussian_weights(sigma)
        return _one(cg, "blur", source, f0=step, i0=(radius,), weights=weights)
    wide = _wide_kernels(sigma)
    if wide is None:
        half = sigma / math.sqrt(2)
        first = _gaussian_1d(cg, source, half, step)
        with cg._keep(source):
            return _gaussian_1d(cg, first, half, step)
    s, tent, gauss = wide
    first = _pass(cg, cg._scratch(source), source, step, tent)
    with cg._keep(source):
        return _pass(cg, cg._scratch(first), first, (s * step[0], s * step[1]), gauss)


@singledispatch
def apply_effect(effect, compositor, source):
    """Register a custom type with @apply_effect.register(MyEffect).

    A handler receives (effect, compositor, source_slot), writes a scratch
    slot and returns its index. Returning source skips the effect exactly.
    """
    raise TypeError(f"no layer effect handler for {type(effect).__name__}")


@apply_effect.register(Blur)
def _blur(effect, cg, source):
    sigma = effect.sigma if effect.in_pixels else effect.sigma * cg.ppu
    if sigma < 0.3:
        return source
    return _gaussian_hv(cg, source, sigma)


@apply_effect.register(Dof)
def _dof(effect, cg, source):
    return apply_effect(Blur(effect.current_sigma), cg, source) if effect.current_sigma > 1e-6 else source


@apply_effect.register(BoxBlur)
def _box(effect, cg, source):
    requested = max(round(effect.radius * cg.ppu), 1)
    radius = min(requested, 63)
    if requested > 63:
        warnings.warn(
            f"box-kernel-radius-limit: radius {effect.radius} units is {requested} px; weights[64] caps it at 63",
            RuntimeWarning,
            stacklevel=2,
        )
    weights = np.full(radius + 1, np.float32(1 / (2 * radius + 1)), dtype=np.float32)
    return cg._blur_hv(source, radius, weights)


@apply_effect.register(DirectionalBlur)
def _directional(effect, cg, source):
    sigma = effect.sigma * cg.ppu
    if sigma < 0.3:
        return source
    cos, sin = math.cos(effect.angle), math.sin(effect.angle)
    if cg.flip_y:
        # A Scene's textures hold the picture top row first, so the scene's angle is −angle on
        # them. The blur is symmetric in ±step: keep the sign of the larger component, and a
        # horizontal or vertical smear sums its taps in the same order as before, to the bit.
        cos, sin = (-cos, sin) if abs(sin) > abs(cos) else (cos, -sin)
    return _gaussian_1d(cg, source, sigma, (cos / cg.width, sin / cg.height))


@apply_effect.register(RadialBlur)
def _radial(effect, cg, source):
    if effect.strength == 0:
        return source                                   # 32 samples of one texel: the same texel
    y = effect.center_point[1] / FRAME_HEIGHT
    return _one(
        cg,
        "zoom",
        source,
        # uv.y grows down the picture in a Scene (flip_y), up in render_composition
        f0=(0.5 + effect.center_point[0] / FRAME_WIDTH, 0.5 - y if cg.flip_y else 0.5 + y, effect.strength),
    )


@apply_effect.register(Bloom)
def _bloom(effect, cg, source):
    if effect.intensity == 0:
        # the pyramid would be added × 0: what reaches the picture is the saturating sum, min(layer, 1)
        return cg._quad("saturate", cg._scratch(source), source)
    sigma = max(effect.sigma * cg.ppu, 0.5)
    halo = 4
    with cg._keep(source, 4, 5):
        for index, amount in enumerate((sigma, 2 * sigma, 4 * sigma)):
            bright = _one(cg, "bright", source, f0=(effect.threshold,))
            _gaussian_hv(cg, bright, amount)
            other = 5 if halo == 4 else 4
            if index == 0:
                cg._quad("saturate", other, bright)
            else:
                cg._quad("add2", other, halo, bright, quad_params(f0=(1,)))
            halo = other
    with cg._keep(halo):
        return cg._quad("add2", cg._scratch(source), source, halo, quad_params(f0=(effect.intensity,)))


@apply_effect.register(Glitch)
def _glitch(effect, cg, source):
    if effect.intensity <= 0:
        return source
    return _one(
        cg,
        "glitch",
        source,
        i0=(effect.current_frame, _noise_seed(effect, effect.seed), max(effect.rate, 1), max(effect.slices, 1)),
        f0=(
            _clip(effect.intensity),
            effect.rgb_shift * cg.ppu / cg.width,
            max(effect.block * cg.ppu / cg.width, 1e-4),
            max(effect.block * cg.ppu / cg.height, 1e-4),
        ),
    )


@apply_effect.register(CRT)
def _crt(effect, cg, source):
    if effect.intensity <= 0 or (
        _clip(effect.scan_depth) == 0
        and _clip(effect.mask) == 0
        and effect.curvature == 0
        and _clip(effect.vignette) == 0
        and effect.roll == 0
    ):
        return source
    return _one(
        cg,
        "crt",
        source,
        f0=(_clip(effect.intensity), max(effect.scanlines, 0), _clip(effect.scan_depth), _clip(effect.mask)),
        f1=(effect.curvature, _clip(effect.vignette), effect.roll, cg.height),
    )


@apply_effect.register(VHS)
def _vhs(effect, cg, source):
    if effect.intensity <= 0 or (
        effect.jitter == 0
        and effect.chroma_bleed == 0
        and _clip(effect.noise) == 0
        and _clip(effect.head_switch) == 0
    ):
        return source                                   # the shader returns its texel unmoved
    return _one(
        cg,
        "vhs",
        source,
        i0=(effect.current_frame, _noise_seed(effect, effect.seed), max(effect.rate, 1)),
        f0=(_clip(effect.intensity), effect.jitter * cg.ppu / cg.width, effect.chroma_bleed * cg.ppu / cg.width, _clip(effect.noise)),
        f1=(_clip(effect.head_switch),),
    )


@apply_effect.register(ColorAdjust)
def _color(effect, cg, source):
    if effect.brightness == effect.contrast == effect.saturation == 1 and effect.hue == 0:
        return source
    return _one(cg, "color", source, f0=(effect.brightness, effect.contrast, effect.saturation, effect.hue))


@apply_effect.register(Pixelate)
def _pixelate(effect, cg, source):
    pixels = effect.size * cg.ppu
    if pixels < 1:
        return source
    return _one(cg, "pixelate", source, f0=(pixels / cg.width, pixels / cg.height))


@apply_effect.register(Vignette)
def _vignette(effect, cg, source):
    if effect.amount <= 0:
        return source
    return _one(cg, "vignette", source, f0=(_clip(effect.amount), effect.radius, effect.feather))


@apply_effect.register(Grain)
def _grain(effect, cg, source):
    if effect.amount <= 0:
        return source
    return _one(
        cg,
        "grain",
        source,
        i0=(effect.current_frame, _noise_seed(effect, effect.seed), max(effect.rate, 1), max(effect.levels, 1)),
        f0=(_clip(effect.amount),),
    )


@apply_effect.register(ChromaticAberration)
def _chroma(effect, cg, source):
    if effect.amount == 0:
        return source
    pixels = effect.amount * cg.ppu
    return _one(cg, "chroma", source, f0=(2 * pixels / cg.width, 2 * pixels / cg.height))


@apply_effect.register(Sharpen)
def _sharpen(effect, cg, source):
    sigma = effect.sigma * cg.ppu
    if effect.amount <= 0 or sigma < 0.3:
        return source
    blurred = _gaussian_to(cg, source, sigma)
    with cg._keep(blurred):
        return cg._quad("sharpen", cg._scratch(source), source, blurred, quad_params(f0=(effect.amount,)))


@apply_effect.register(Wave)
def _wave(effect, cg, source):
    if effect.amplitude == 0:
        return source
    amplitude = effect.amplitude * cg.ppu
    wavelength = max(effect.wavelength * cg.ppu, 1.0)
    shift_x = -math.sin(effect.angle) * amplitude / cg.width
    shift_y = math.cos(effect.angle) * amplitude / cg.height
    k = math.tau / wavelength
    phase = effect.phase % math.tau
    along_x = math.cos(effect.angle) * cg.width
    along_y = math.sin(effect.angle) * cg.height
    if cg.flip_y:
        # A Scene's textures hold the picture top row first: the y components change sign,
        # and the phase keeps its origin at the picture's bottom-left corner (uv.y = 1 here).
        shift_y, along_y, phase = -shift_y, -along_y, (phase + k * along_y) % math.tau
    return _one(
        cg,
        "wave",
        source,
        f0=(shift_x, shift_y, k, phase),
        f1=(along_x, along_y),
    )


@apply_effect.register(EdgeDetect)
def _edge(effect, cg, source):
    if effect.amount <= 0:
        return source
    color = (0, 0, 0) if effect.color is None else tuple(srgb_to_linear(float(channel)) for channel in color_to_rgba(effect.color)[:3])
    return _one(
        cg,
        "edge",
        source,
        f0=(effect.thickness / cg.width, effect.thickness / cg.height, effect.amount),
        f1=color,
        i0=(effect.color is not None,),
    )
