"""Numeric text and its interpolation contract."""

import operator

import numpy as np

from janim.constants import DEFAULT_FONT_SIZE, DOWN, LEFT, RIGHT, UP, WHITE
from janim.core.mobject import VMobject
from .text import GL_SIZE_TEXT, Text, character_ranges, style_pairs, text_size


# What the constructor hands to Text for the glyphs, and set_value hands it again.
_GLYPH_KEYWORDS = (
    "font", "t2c", "t2w", "fill_color", "fill_opacity", "stroke_color",
    "stroke_opacity", "stroke_width", "joint_type", "z_index",
)


def _t2c_children(text, t2c, children):
    """The indices of the glyph children whose characters a t2c pattern names.

    Text makes one child per visible glyph, keyed by its character; a space
    makes none, so characters and children are walked side by side.
    """
    named = dict.fromkeys(
        index
        for pattern, _ in style_pairs(t2c)
        for selected in character_ranges(pattern, text)
        for index in selected
    )
    indices = []
    child = 0
    for index, character in enumerate(text):
        if child < len(children) and character in children[child].keys:
            if index in named:
                indices.append(child)
            child += 1
    return indices


def _tex_unit(unit):
    return unit is not None and ("\\" in str(unit) or str(unit).startswith("^"))


def _append_tex_unit(group, unit, size, color):
    if not _tex_unit(unit):
        return group
    from .tex import Tex

    unit = str(unit)
    superscript = unit.startswith("^")
    label = Tex(
        "{}" + unit if superscript else unit,
        font_size=size * DEFAULT_FONT_SIZE * GL_SIZE_TEXT,
        color=color,
    )
    label.next_to(
        group.submobjects[-1],
        RIGHT,
        buff=0.001 * size * DEFAULT_FONT_SIZE * GL_SIZE_TEXT,
        aligned_edge=DOWN,
    )
    if superscript:
        label.align_to(group, UP)
    children = list(label.submobjects)
    label.remove(*children)
    group.add(*children).center()
    return group


def decimal_string(value, places, include_sign=False, unit=None):
    places = operator.index(places)
    number = float(value)
    result = str(round(number)) if places <= 0 else f"{number:.{places}f}"
    if result.startswith("-") and all(character in "0." for character in result[1:]):
        result = result[1:]
    if include_sign and not result.startswith("-"):
        result = "+" + result
    return result if unit is None or _tex_unit(unit) else result + str(unit)


class DecimalNumber(Text):
    def __init__(
        self,
        value=0.0,
        num_decimal_places=2,
        size=None,
        font_size=None,
        color=WHITE,
        include_sign=False,
        unit=None,
        edge_to_fix=LEFT,
        integer=False,
        **kwargs,
    ):
        self.value = float(value)
        self.num_decimal_places = operator.index(num_decimal_places)
        self.number_color = color
        self.include_sign = bool(include_sign)
        self.unit = unit
        self.edge_to_fix = np.array(edge_to_fix, dtype=np.float32)
        self.integer = bool(integer)
        self._glyph_config = {name: kwargs[name] for name in _GLYPH_KEYWORDS if name in kwargs}
        size = text_size(size, font_size, GL_SIZE_TEXT, "DecimalNumber")
        super().__init__(
            decimal_string(self.value, self.num_decimal_places, self.include_sign, unit),
            size=size,
            color=color,
            **kwargs,
        )
        _append_tex_unit(self, unit, size, color)

    @property
    def group(self):
        return self

    def get_value(self):
        return round(self.value) if self.integer else self.value

    def _handle_scale_side_effects(self, factor):
        # Keep the uniform scale through subsequent glyph rebuilds.
        if np.isscalar(factor):
            self.size *= float(factor)
            self.font_size *= float(factor)

    def set_value(self, value):
        """Rebuild the digits for `value` as the constructor built them.

        The glyphs keep the font, `t2w`, `t2c` and style keywords the number
        was made with, and the style of its first glyph (so a `set_color` or
        a fade made since carries over); the characters `t2c` names keep its
        colours in every new string. `edge_to_fix` stays where it was.
        """
        uniforms = {
            name: item.copy() if isinstance(item, np.ndarray) else item
            for name, item in self.uniforms.items()
        }
        depth_test = self.depth_test
        keys = self.get_keys()
        anchor = self.get_bounding_box_point(self.edge_to_fix)
        first = next((mob for mob in self.get_family() if mob.has_points()), None)
        text = decimal_string(value, self.num_decimal_places, self.include_sign, self.unit)
        fresh = Text(text, size=self.size, color=self.number_color, **self._glyph_config)
        _append_tex_unit(fresh, self.unit, self.size, self.number_color)
        t2c = self._glyph_config.get("t2c")
        if first is not None and t2c:
            self._carry_style_keeping_t2c(fresh, text, t2c)
        elif first is not None:
            fresh.match_style(first)
        fresh.move_to(anchor, aligned_edge=self.edge_to_fix)
        if keys:
            fresh.set_key(keys[0])
            for key in keys[1:]:
                fresh.add_key(key)
        if len(self.submobjects) != len(fresh.submobjects):
            self.set_submobjects([child.copy() for child in fresh.submobjects])
            if first is not None:
                # become() leaves z_index to the members: the new ones take the first glyph's.
                for member in self.get_family()[1:]:
                    member.z_index = first.z_index
        VMobject.become(self, fresh)
        # This internal rebuild recomputes fresh bounding boxes, unlike public copy.
        self.refresh_bounding_box(recurse_down=True)
        for child in self.get_family():
            # set_uniforms also puts back the joint_type attribute the renderer reads.
            child.set_uniforms(uniforms)
            child.depth_test = depth_test
        self.value = float(value)
        self.string = text
        return self

    def _carry_style_keeping_t2c(self, fresh, text, t2c):
        # The restyle is read from the first glyph t2c does not colour; without
        # one there is nothing to read it from, and the new glyphs keep the
        # constructor's style.
        named = _t2c_children(self.string, t2c, self.submobjects)
        source = next(
            (child for index, child in enumerate(self.submobjects) if index not in named and child.has_points()),
            None,
        )
        if source is None:
            return
        coloured = [fresh.submobjects[index] for index in _t2c_children(text, t2c, fresh.submobjects)]
        names = ("fill_rgba", "stroke_rgba", "default_fill_rgba", "default_stroke_rgba")
        colours = [[getattr(child, name)[..., :3].copy() for name in names] for child in coloured]
        fresh.match_style(source)
        # t2c's colours go back on top; opacity and width stay the carried ones.
        for child, rgbs in zip(coloured, colours):
            for name, rgb in zip(names, rgbs):
                getattr(child, name)[..., :3] = rgb

    set_number = set_value

    def increment_value(self, delta):
        return self.set_value(self.value + delta)

    def interpolate(self, first, second, alpha, **kwargs):
        super().interpolate(first, second, alpha, **kwargs)
        if isinstance(first, DecimalNumber) and isinstance(second, DecimalNumber):
            self.value = first.value + float(alpha) * (second.value - first.value)
            self.size = first.size + float(alpha) * (second.size - first.size)
            self.font_size = first.font_size + float(alpha) * (second.font_size - first.font_size)
        return self

    def become(self, other, match_updaters=False):
        super().become(other, match_updaters=match_updaters)
        if isinstance(other, DecimalNumber):
            for name in (
                "value", "num_decimal_places", "size", "font_size", "number_color",
                "include_sign", "unit", "integer", "string", "font", "_glyph_config",
            ):
                setattr(self, name, getattr(other, name))
            self.edge_to_fix = other.edge_to_fix.copy()
        return self

    def _end_transform_on(self, other):
        """What a Transform that reached `other`, a number, leaves: `other` glyph for glyph.

        The morph ends with `other`'s outlines, but in the family it was aligned to
        (curves split, a glyph padded in when the count changed) and with this number's
        string. `become` carries the value, the string and the glyph keywords; the
        glyph count is set first, as `set_value` sets it, so no padding is left and
        `other` is not padded either."""
        if len(self.submobjects) != len(other.submobjects):
            self.set_submobjects([child.copy() for child in other.submobjects])
        return self.become(other)


class Integer(DecimalNumber):
    def __init__(self, value=0, num_decimal_places=0, **kwargs):
        super().__init__(value, num_decimal_places=num_decimal_places, integer=True, **kwargs)


IntegerMobject = Integer


class Variable(VMobject):
    """"label = value", the value following a `ValueTracker` (CE's).

    A string label goes through LaTeX (`Tex`, CE's `MathTex`); any mobject is
    used as it is. The "=" becomes a child of the label, as in CE.
    `var_type` is `DecimalNumber` (with `num_decimal_places`) or `Integer`;
    `variable.tracker` is the `ValueTracker` to animate, and
    `variable.label` and `variable.value` are the two parts.
    """

    def __init__(self, var, label, var_type=None, num_decimal_places=2, **kwargs):
        from janim.core.trackers import ValueTracker
        from .tex import Tex

        var_type = DecimalNumber if var_type is None else var_type
        if not (isinstance(var_type, type) and issubclass(var_type, DecimalNumber)):
            raise TypeError("Variable's var_type is DecimalNumber or Integer")
        super().__init__(**kwargs)
        self.label = Tex(label) if isinstance(label, str) else label
        equals = Tex("=").next_to(self.label, RIGHT)
        self.label.add(equals)
        self.tracker = ValueTracker(var)
        if issubclass(var_type, Integer):
            self.value = var_type(self.tracker.get_value())
        else:
            self.value = var_type(
                self.tracker.get_value(),
                num_decimal_places=num_decimal_places,
            )
        tracker = self.tracker
        self.value.add_updater(lambda value: value.set_value(tracker.get_value()))
        self.value.next_to(self.label, RIGHT)
        self.add(self.label, self.value)
