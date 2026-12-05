"""Point clouds: DotCloud, TrueDot, GlowDots and PGroup.

A cloud keeps one radius and one RGBA per point; the renderer draws each as an
instanced disc (`render_kind = "dots"`). The verbs called on a cloud use the
f64 forms; a Group verb reaches `points` through the generic path.
"""

import numpy as np

from janim.constants import GREY_C, YELLOW
from .algebra import apply_matrix_rows, rotation_matrix
from .colorspace import color_gradient, color_to_rgba, rgb_to_hex
from .mobject import Group, Mobject, VMobject
from .transforms import point3, point_rows

DEFAULT_TRUE_DOT_RADIUS = 0.05
DEFAULT_GLOW_DOT_RADIUS = 0.2


def _cloud_points(points):
    """An (n, 3) float32 array, read by the rule every path entry reads by (`point_rows`):
    rows of (x, y, z), one bare point, a flat list of coordinates, or rows of (x, y, z)
    pairs such as (n, 6). Rows whose width is not a multiple of 3 are refused: an (n, 2)
    array used to be reshaped into 2n / 3 points that were never there."""
    return point_rows(points)


class DotCloud(Mobject):
    render_kind = "dots"
    is_interpolable = True
    _transform_bbox = False

    def __init__(
        self,
        points=(),
        *,
        color=GREY_C,
        opacity=1.0,
        radius=DEFAULT_TRUE_DOT_RADIUS,
        glow_factor=0.0,
        anti_alias_width=2.0,
        **kwargs,
    ):
        super().__init__(**kwargs)
        points = _cloud_points(points)
        self.points = points.copy()
        # The style of points the cloud does not have yet (an empty cloud filled later).
        self.default_fill_rgba = color_to_rgba(color, opacity)
        self.default_radius = np.float32(radius)
        self.radii = np.full(len(points), np.float32(radius), dtype=np.float32)
        self.rgba = np.tile(color_to_rgba(color, opacity), (len(points), 1))
        self.glow_factor = float(glow_factor)
        self.anti_alias_width = float(anti_alias_width)
        self.note_changed_data()

    def __repr__(self):
        glow = f", glow={self.glow_factor}" if self.glow_factor > 0 else ""
        return f"DotCloud({len(self.points)} points, r~{round(self.get_radius(), 3)}{glow})"

    # ── points ───────────────────────────────────────────────────────────
    def set_points(self, points):
        """New points; radii and colours are refitted (kept, trimmed or the last repeated)."""
        points = _cloud_points(points)
        n = len(points)

        def refit(values, fallback):
            if not len(values):
                return np.repeat(np.asarray(fallback, dtype=np.float32)[None], n, axis=0)
            if n <= len(values):
                return values[:n].copy()
            return np.concatenate((values, np.repeat(values[-1:], n - len(values), axis=0)))

        self.radii = refit(self.radii, self.default_radius).reshape(n)
        self.rgba = refit(self.rgba, self.default_fill_rgba).reshape(n, 4)
        self.points = points.copy()
        return self.note_changed_data()

    # ── radii and glow ───────────────────────────────────────────────────
    def set_radius(self, radius):
        self.radii.fill(np.float32(radius))
        self.default_radius = np.float32(radius)
        return self

    def set_radii(self, radii):
        radii = np.asarray(radii, dtype=np.float32).reshape(-1)
        if len(radii) != len(self.points):
            raise ValueError(f"set_radii: {len(radii)} radii for {len(self.points)} points")
        self.radii[:] = radii
        return self

    def get_radii(self):
        return self.radii

    def get_radius(self):
        return 0.0 if not len(self.radii) else float(self.radii.max())

    def scale_radii(self, factor):
        self.radii *= np.float32(factor)
        return self

    def set_glow_factor(self, glow_factor):
        self.glow_factor = float(glow_factor)
        return self

    def get_glow_factor(self):
        return self.glow_factor

    # ── colour ───────────────────────────────────────────────────────────
    def set_color(self, color=None, opacity=None, recurse=True):
        if color is not None:
            rgb = color_to_rgba(color, 1.0)[:3]
            self.rgba[:, :3] = rgb
            self.default_fill_rgba[:3] = rgb
        if opacity is not None:
            self.rgba[:, 3] = np.float32(opacity)
            if np.ndim(opacity) == 0:                 # one per point is not a style for points to come
                self.default_fill_rgba[3] = np.float32(opacity)
        return self

    def set_opacity(self, opacity, recurse=True):
        return self.set_color(opacity=opacity)

    def get_opacity(self):
        return 1.0 if not len(self.rgba) else float(self.rgba[0, 3])

    def set_colors(self, colors, *, opacity=None):
        """Per-point colours (a colormap over speeds); lengths must match."""
        if len(colors) != len(self.points):
            raise ValueError(f"set_colors: {len(colors)} colours for {len(self.points)} points")
        if isinstance(colors, np.ndarray) and colors.ndim == 2 and colors.shape[1] in (3, 4):
            self.rgba[:, :3] = colors[:, :3].astype(np.float32)     # rgb(a) rows in [0, 1], e.g. a color_gradient
        else:
            for index, color in enumerate(colors):
                self.rgba[index, :3] = color_to_rgba(color, 1.0)[:3]
        if opacity is not None:
            self.rgba[:, 3] = np.float32(opacity)
        return self

    def set_fill(self, color=None, opacity=None, recurse=True):
        """A dot is a filled disc: its fill IS its colour, so this is `set_color` (children,
        if the cloud has any, take it as from any mobject)."""
        self.set_color(color, opacity)
        return super().set_fill(color, opacity, recurse)

    def set_stroke(self, color=None, width=None, opacity=None, recurse=True, **kwargs):
        """A cloud has no outline. A call that draws none (an opacity alone, a width of 0)
        is accepted and changes nothing here: the fades send `set_stroke(opacity=0)` to
        whatever they fade. A call that asks for a visible outline raises."""
        widths = None if width is None else np.asarray(width, dtype=np.float32)
        if (widths is not None and np.any(widths > 0)) or (color is not None and widths is None):
            raise TypeError(
                f"a {type(self).__name__} has no stroke: its dots are filled discs; "
                "colour them with set_color or set_fill and size them with set_radius",
            )
        return super().set_stroke(color, width, opacity, recurse, **kwargs)

    def set_color_by_gradient(self, *colors, direction=None):
        """One colour per point, along the array order, mixed as `color_gradient` mixes
        (ManimGL's PMobject); every point keeps its own opacity. With `direction`
        (e.g. RIGHT) each point takes the colour where it lies across the cloud's
        bounding box along it, mixed linearly by channel, as a mobject's
        `set_color_by_gradient(direction=)` does."""
        if not len(self.rgba):
            return self
        if direction is None:
            self.rgba[:, :3] = color_gradient(colors, len(self.rgba))[:, :3]
            return self
        from .colorspace import _gradient_at

        direction = np.asarray(direction, dtype=np.float64)
        if direction.shape != (3,) or not np.all(np.isfinite(direction)) or not np.any(direction):
            raise ValueError("a gradient direction needs three finite components, not all zero")
        x, y, z = direction
        direction = direction / np.sqrt(x * x + y * y + z * z)
        points = self.points.astype(np.float64)
        along = (points[:, 0] * direction[0] + points[:, 1] * direction[1]) + points[:, 2] * direction[2]
        low, high = along.min(), along.max()
        times = (along - low) / (high - low) if high > low else np.zeros(len(along))
        self.rgba[:, :3] = _gradient_at(colors, times, by="channels")[:, :3]
        return self

    def set_fill_by_gradient(self, *colors, direction=None):
        return self.set_color_by_gradient(*colors, direction=direction)

    def set_stroke_by_gradient(self, *colors, direction=None):
        raise TypeError(
            f"a {type(self).__name__} has no stroke: colour its dots with set_color_by_gradient",
        )

    def get_color(self):
        """The first point's colour, as ManimGL's (an empty cloud: the colour it was given)."""
        return rgb_to_hex(self.rgba[0] if len(self.rgba) else self.default_fill_rgba)

    def get_fill_color(self):
        return self.get_color()

    def get_fill_opacity(self):
        return float(self.rgba[0, 3] if len(self.rgba) else self.default_fill_rgba[3])

    def match_style(self, other, recurse=True):
        """A cloud takes the colour and opacity `other` shows and no outline, which it has
        not: ManimGL's Mobject.match_style, which a GL cloud uses, is
        `set_color(other.get_color())` and `set_opacity(other.get_opacity())`, the fill's
        if `other` has one and its outline's if not. So `cloud.match_style(Square())`
        paints the dots in the square's outline colour, as in GL, instead of handing
        `set_stroke` the square's width 4, which a cloud refuses."""
        fill_opacity = other.get_fill_opacity()
        opacity = fill_opacity if fill_opacity > 0 else other.get_stroke_opacity()
        self.set_color(other.get_color(), opacity)
        if recurse and self.submobjects:
            sources = other.submobjects or [other]
            count = max(len(self), len(sources))
            for index in range(count):
                self.submobjects[index * len(self) // count].match_style(sources[index * len(sources) // count])
        return self

    def get_stroke_color(self):
        """A cloud has no outline: its stroke reads as none (width and opacity 0) in the dots'
        colour, so `match_style(cloud)` takes that colour and drops the outline."""
        return self.get_color()

    def get_stroke_opacity(self):
        return 0.0

    def get_stroke_width(self):
        return 0.0

    def make_3d(self, reflectiveness=0.5, gloss=0.1, shadow=0.2):
        """ManimGL's fake spheres: shading plus the z-buffer."""
        self.uniforms["shading"] = np.array((reflectiveness, gloss, shadow), dtype=np.float32)
        self.depth_test = True
        return self

    def set_shading(self, reflectiveness=None, gloss=None, shadow=None, recurse=True):
        current = self.uniforms["shading"]
        values = [current[0], current[1], current[2]]
        for index, value in enumerate((reflectiveness, gloss, shadow)):
            if value is not None:
                values[index] = value
        self.uniforms["shading"] = np.array(values, dtype=np.float32)
        return self

    # ── extent ───────────────────────────────────────────────────────────
    def _expand_leaf_box(self, low, high):
        radius = np.float32(self.get_radius())
        np.subtract(low, radius, out=low)
        np.add(high, radius, out=high)

    def get_bounding_box(self):
        self._needs_new_bounding_box = True
        return super().get_bounding_box()

    def get_center_of_mass(self):
        total = np.zeros(3, dtype=np.float64)
        count = 0
        for mob in self.get_family():
            if isinstance(mob, (DotCloud, VMobject)):
                for point in mob.points:
                    total += point.astype(np.float64)
                    count += 1
        if count == 0:
            return np.zeros(3, dtype=np.float32)
        return (total / count).astype(np.float32)

    # ── the verbs of a cloud ─────────────────────────────────────────────
    def _cloud_pivot(self, about_point, about_edge):
        pivot = self._pivot(about_point, about_edge)
        return (self.get_center() if pivot is None else pivot).astype(np.float64)

    def scale(self, factor, min_scale_factor=1e-8, about_point=None, about_edge=(0, 0, 0), scale_radii=True):
        """Scales the points in f64; the radii follow (GL parity) unless `scale_radii=False`."""
        center = self._cloud_pivot(about_point, about_edge)
        f = float(factor)
        self.points[:] = center + f * (self.points.astype(np.float64) - center)
        if scale_radii:
            self.radii *= np.float32(abs(f))
        return self.note_changed_data()

    def rotate(self, angle, axis=(0, 0, 1), about_point=None, about_edge=(0, 0, 0)):
        center = self._cloud_pivot(about_point, about_edge)
        matrix = rotation_matrix(float(angle), axis)
        self.points[:] = center + apply_matrix_rows(self.points.astype(np.float64) - center, matrix)
        return self.note_changed_data()

    # ── interpolation ────────────────────────────────────────────────────
    def pointwise_become_partial(self, cloud, a, b):
        """Show only the points of `cloud` from index int(a·n) up to int(b·n), as ManimGL's
        PMobject reveals a cloud (`ShowCreation`, `Uncreate`). Unlike GL the count does not
        change: the other points stay, at opacity 0, so an updater that writes the arrays in
        place keeps working during the reveal and a later Transform still pairs point k with
        point k. (In a depth-tested cloud a hidden dot still writes depth, as the transparent
        rim of a glowing one does.)"""
        n = len(cloud.points)
        lower = int(min(max(float(a), 0.0), 1.0) * n)
        upper = int(min(max(float(b), 0.0), 1.0) * n)
        for name in ("points", "radii", "rgba"):
            source, current = getattr(cloud, name), getattr(self, name)
            if current.shape == source.shape:
                current[:] = source
            else:
                setattr(self, name, source.copy())
        self.rgba[:lower, 3] = 0
        self.rgba[upper:, 3] = 0
        return self.note_changed_data()

    def align_data(self, other, **kwargs):
        if not isinstance(other, DotCloud) or len(other.points) != len(self.points):
            raise ValueError(
                f"Transform between DotClouds needs equal sizes "
                f"({len(self.points)} vs {len(getattr(other, 'points', ()))}): pointwise lerp is the whole story",
            )
        return self

    def interpolate(self, first, second, alpha, **kwargs):
        t = np.float32(alpha)
        self.points[:] = first.points + t * (second.points - first.points)
        self.radii[:] = (1 - t) * first.radii + t * second.radii
        self.rgba[:] = (1 - t) * first.rgba + t * second.rgba
        self.glow_factor = first.glow_factor + float(alpha) * (second.glow_factor - first.glow_factor)
        return self.note_changed_data()

    def become(self, other, match_updaters=False):
        self.points = other.points.copy()
        self.radii = other.radii.copy()
        self.rgba = other.rgba.copy()
        # the style of points to come is part of the cloud too (an emptied cloud refills from it)
        self.default_fill_rgba = other.default_fill_rgba.copy()
        self.default_radius = other.default_radius
        self.glow_factor = other.glow_factor
        self.uniforms["shading"] = other.uniforms["shading"].copy()
        self.depth_test = other.depth_test
        if match_updaters:
            self.match_updaters(other)
        return self.note_changed_data()


def TrueDot(center=(0, 0, 0), **kwargs):
    """One honest disc (ManimGL's name for the shader too)."""
    return DotCloud([point3(center)], **kwargs)


def GlowDots(points=(), *, color=YELLOW, radius=DEFAULT_GLOW_DOT_RADIUS, glow_factor=2.0, **kwargs):
    """The glow preset: a bigger radius and the `pow(1 - r, 2)` falloff."""
    return DotCloud(points, color=color, radius=radius, glow_factor=glow_factor, **kwargs)


def GlowDot(center=(0, 0, 0), **kwargs):
    return GlowDots([point3(center)], **kwargs)


class PGroup(Group):
    """A Group that accepts point clouds only."""

    def __init__(self, *clouds, **kwargs):
        for index, cloud in enumerate(clouds):
            if not isinstance(cloud, DotCloud):
                raise TypeError(
                    f"PGroup takes point clouds (DotCloud, TrueDot, GlowDots) and member {index} "
                    f"is a {type(cloud).__name__}; use Group for a mixed bag",
                )
        super().__init__(*clouds, **kwargs)
