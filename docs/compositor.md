# Layers and effects

A `Composition` defines what is drawn. Scene roots still receive their
updaters, but drawing comes from the layers, from bottom to top.
Within a layer, objects are drawn as in the direct path; between layers,
composition and effects work in premultiplied linear light.
The three fill shaders discard the Loop–Blinn triangle of a straight edge
thinner than 2⁻⁹ window pixels: lavapipe produced a NaN texel there that
the composited path propagated through any effect. Setting
`_FILL_THIN_PX = 0` in `janim/backend/wgpu/pipelines.py` disables that
discard.

```python
from janim import *


class LayerExample(Scene):
    def construct(self):
        square = Square(fill_color=BLUE, fill_opacity=1)
        disc = Circle(fill_color=RED, fill_opacity=0.7).shift(RIGHT)
        blur = Blur(0.12)
        self.use_composition(
            Composition(
                Layer(square, effects=[blur]),
                Layer(disc, blend="screen"),
                background=(0.03, 0.04, 0.05, 1),
            ),
        )
        self.play(disc.animate.shift(LEFT))
        self.wait()
```

Blend modes are `normal`, `add`, `multiply`, `screen` and `overlay`; any
other name is a `ValueError` when the `Layer` is built.
Layer opacity multiplies its finished image. `Layer(composition)` nests a
composition with its own accumulators; `Layer(effects=[...])` applies its
effects to the composite below. An adjustment layer only carries effects:
mask, opacity, blend, matte, camera and window are errors.

`Mask(*mobjects, invert=False, feather=0, hard=False, luma=False)` clips
the content. `crop(*mobjects, inside=shape)` and `crop(*mobjects, minus=shape)`
build those cutouts. The mask is drawn in the parent's space, after placing
the window. Its feather is also measured in that space.
A `matte="alpha"`, `"luma"`, `"alpha_inv"` or `"luma_inv"` consumes the
next layer: its whole picture (content or precomp, camera, effects, window
and mask) is the coverage; its opacity and blend are not used.

`Layer(*world, camera=view, window=rectangle)` creates a view of the world
in a window. `view` is a `CameraFrame`; the rectangle is projected with the
parent's camera and its aspect ratio crops the center of the view. Its
effects are computed before scaling it down to the window, at its camera's
scale. Inner cameras override the view inherited from a precomposition.

Shared objects update once. Scene roots run first, followed by content and
masks, and finally cameras and windows that were not already in those lists.
`remove` and animation replacements also traverse nested layers. `clear`
only empties roots. `describe(scene)` shows the layer and mask tree alongside
the roots.

What the scene adds is drawn only when a layer holds it. What an animation
builds for itself — the outline of `Circumscribe` or `FlashAround`, the lines
of `Flash`, the copies of `TransformFromCopy`, `FadeTransform` or
`TransformMatchingTex` — joins the first layer that draws the mobject it
decorates, after that layer's content, while the animation runs (a remover
takes it out again; `TransformFromCopy` leaves its target in its place). A
point target goes to the top plain layer (no effect, mask, matte, window or
camera of its own, normal blend, full opacity), and when there is none the
animation warns. Nothing is placed when a layer already holds it, so a scene
that files its own additions in layers keeps its choice. A custom animation
names the mobject it decorates in `self.drawn_with` (`None` for a point).

| Effect | Main parameters | Unit |
|---|---|---|
| `Blur(sigma, in_pixels=False)` | sigma | Scene units, or explicit pixels |
| `BoxBlur(radius)` | radius | Scene units |
| `DirectionalBlur(sigma, angle)` | sigma, angle | Scene units and radians |
| `RadialBlur(strength, center_point=(0, 0))` | strength, center_point | Fraction and scene units |
| `Dof(focus=None, aperture=0.4, max_sigma=4)` | Distance to the focal plane | Scene units |
| `Bloom(threshold=0.6, intensity=1, sigma=0.15)` | Threshold, gain, sigma | Linear light and scene units |
| `Glitch()` | intensity, seed, rate, rgb_shift, slices, block | Scene units and frames |
| `CRT()` | intensity, scanlines, scan_depth, mask, curvature, vignette, roll | Counts and fractions |
| `VHS()` | intensity, seed, rate, chroma_bleed, jitter, noise, head_switch | Scene units, frames and fractions |
| `ColorAdjust()` | brightness, contrast, saturation, hue | Factors and radians |
| `Pixelate(size=0.2)` | size | Scene units |
| `Vignette()` | amount, radius, feather | Fractions of the half-diagonal |
| `Grain()` | amount, seed, rate, levels=8 | Factors and frames |
| `ChromaticAberration(amount=0.1)` | amount | Scene units |
| `Sharpen(amount=0.6, sigma=0.05)` | amount, sigma | Factor and scene units |
| `Wave()` | amplitude, wavelength, angle, phase | Scene units and radians |
| `EdgeDetect()` | amount, color, thickness | Factor, color and pixels |

Built-in effects sample the nearest edge texel when a filter reaches outside
the layer image. A blur or bloom touching one side stays on that side.
Custom shaders registered with `effect_shader` use repeat addressing.

Places and directions are the scene's in every route: `RadialBlur`'s
`center_point` is a point of the frame, `DirectionalBlur` and `Wave` act
along `angle` measured counterclockwise from +x, the VHS head-switch band
tears the bottom of the picture and a positive `CRT` `roll` moves the picture
down. Noise and pixel grids (`Glitch`'s bands, `Grain`, `Pixelate`'s cells,
the VHS rows) are laid on the texture's own pixels.

Fields are mutable and can change from an updater. `rate` counts frames.
Noise mixes the seed with the type name and the scene's frame index; it
does not consult an external clock. A `current_frame` field receives that
index automatically and requires a mutable object.

`VHS`'s `intensity` is its master dial: it scales the jitter, the
head-switch tear, the noise and the colour smear alike, so the smear reaches
`chroma_bleed × intensity` scene units. The defaults (`intensity=0.5`,
`chroma_bleed=0.30`) smear 0.15, what a default `VHS()` always smeared.

An effect with its controls at identity skips the pass — `RadialBlur(0)`
and a `VHS` or `CRT` with every other dial at zero included — with two
exceptions: `BoxBlur(0)` uses at least a one-pixel radius, and
`Bloom(intensity=0)` keeps its saturating sum `min(layer, 1)`, one pass
instead of the pyramid.

A Gaussian — `Blur`, `Dof`, each level of `Bloom`, `DirectionalBlur`,
`Sharpen`, a mask's `feather` — is the same σ in scene units at every
resolution. The blur pass holds a radius of 63 pixels (σ up to 21 px); a
wider σ runs as a tent of 2s − 1 pixels followed by the Gaussian sampled
every s pixels, two passes that fit the kernel and follow the analytic curve
as closely as one that fits (0.3 of an 8-bit level on an edge). A box kernel
past 63 pixels still warns and is cut.

Register a custom shader with `effect_shader`. The handler is registered
by type and receives the source slot; it returns that same slot for
identity, or a scratch slot containing the result. Minimal example:

```python
from dataclasses import dataclass
from janim import apply_effect, effect_shader
from janim.backend.wgpu.uniforms import quad_params


@dataclass
class Posterize:
    levels: float = 6


effect_shader(
    "posterize",
    """
    @fragment
    fn fs_posterize(in: QuadOut) -> @location(0) vec4<f32> {
        let c = sample_a(in.uv);
        let s = floor(unpremult(c) * P.f0.x + 0.5) / P.f0.x;
        return vec4<f32>(s * c.a, c.a);
    }
    """,
)


@apply_effect.register(Posterize)
def posterize(effect, compositor, source):
    if effect.levels <= 1:
        return source
    return compositor._quad(
        "posterize",
        compositor._scratch(source),
        source,
        params=quad_params(f0=(effect.levels,)),
    )
```

Registration adds `sample_a`, `sample_b`, `P`, the noise functions,
`unpremult`/`luma` and the orientation helpers. Registering the same name
again recompiles it on the next use. Built-in names are reserved. Color
effects must divide by alpha before operating and multiply by it afterward.

`in.uv` is the texture's coordinate, and its rows depend on the route: a
`Scene` (video, `render_frame`) holds the picture top row first, so uv (0, 0)
is the top-left corner; `render_composition` (its default `flip_y=False`) and
`read_layer_rgba` hold it bottom row first. `P.flip_y` is 1 in the first case,
and `compositor.flip_y` says the same to the handler. An effect with a place
or a direction works in `janim_upright_uv(in.uv)` — (0, 0) at the bottom-left
and y up in every route — and samples at `janim_texture_uv(p)`; a point of
the frame in a handler is `v = 0.5 + y / FRAME_HEIGHT` upright, `1 - v` on the
texture when `compositor.flip_y` is true.

For use outside `Scene`, `render_composition(comp, camera, rv=rv, cg=cg)`
returns top-down RGB. `read_layer_rgba(layer, camera, rv=rv, cg=cg)`
returns straight RGBA, with the bottom row first. The effects give the same
picture through both and through a `Scene`; only noise and pixel grids,
which follow the texture's rows, differ between the routes.
