"""DecimalNumber's rebuild and the counters' timing.

Run it directly (`python tests/test_numbers.py`) or with pytest. No GPU: the
animations are driven as Scene.play drives them (begin, interpolate, finish).

1. `set_value` rebuilds the digits as the constructor built them. It used to
   build `Text(digits, size, color)`: the font, `t2w`, `t2c` and the
   `joint_type`/`z_index` keywords were lost at the first new value. The
   oracle is a number built fresh with the same arguments at the new value.
2. `ChangingDecimal`, `ChangeDecimalToValue` and `CountInFrom` honour their
   `rate_func` (given to them or to `play`) and apply `time_span` once.
   Measured on the ManimGL fork itself (2026-11-30, ~/Manim/learning/manimgl):
   `ChangeDecimalToValue(DecimalNumber(0), 10)` at alphas 0.1, 0.25, 0.5,
   0.75, 0.9 reads 1, 2.5, 5, 7.5, 9 WHATEVER the rate function (GL never
   calls it), and with `time_span=(0.5, 1)` in 1 s it reads 0, 0, 0, 5, 8.
   ManimCE 0.22 eases with the rate function (its default is smooth). Janim
   keeps GL's linear default, so a counter that passes nothing is unchanged,
   and honours a rate function when one is given. Before, the time span was
   applied twice: 0, 0, 0, 0, 6.
"""
import sys

import numpy as np

from janim import (
    BLUE,
    DOWN,
    LEFT,
    RED,
    UP,
    ChangeDecimalToValue,
    ChangingDecimal,
    CountInFrom,
    DecimalNumber,
    Integer,
    Transform,
    linear,
    prepare_animation,
    smooth,
    there_and_back,
)

ALPHAS = (0.1, 0.25, 0.5, 0.75, 0.9)


class _Skipped(Exception):
    pass


def _require_font(family):
    from janim.text.glyphs import FontNotFound, find_face

    try:
        find_face(family)
    except FontNotFound:
        if "pytest" in sys.modules:
            import pytest

            pytest.skip(f"{family} is not installed")
        raise _Skipped(f"{family} is not installed")


def _placed_like(fresh, other):
    """`fresh` moved so that its bottom-left corner is `other`'s (set_value keeps the left edge)."""
    return fresh.align_to(other, LEFT).align_to(other, DOWN)


def _same_points(first, second, atol=1e-5):
    a, b = first.get_all_points(), second.get_all_points()
    return a.shape == b.shape and np.allclose(a, b, atol=atol)


def _styles(mob):
    return [
        (member.fill_rgba.round(4).tolist(), member.stroke_rgba.round(4).tolist(), member.stroke_width.round(4).tolist())
        for member in mob.family_members_with_points()
    ]


def _values(animation, number, play_rate_func=None):
    animation.update_rate_info(None, play_rate_func, None)
    animation.begin()
    seen = []
    for alpha in ALPHAS:
        animation.interpolate(alpha)
        seen.append(round(float(number.value), 6))
    animation.finish()
    return seen


# ---------------------------------------------------------------- set_value


def test_set_value_keeps_the_font():
    _require_font("Liberation Serif")
    number = DecimalNumber(3.5, font="Liberation Serif")
    number.set_value(4.25)
    fresh = _placed_like(DecimalNumber(4.25, font="Liberation Serif"), number)
    default = _placed_like(DecimalNumber(4.25), number)
    assert not _same_points(fresh, default), "control: the two fonts must give other outlines"
    assert _same_points(number, fresh), "set_value rebuilt the digits in another font"
    assert number.font == "Liberation Serif"


def test_set_value_keeps_the_weight():
    number = DecimalNumber(3.5, t2w={"4": "bold"})
    number.set_value(4.25)
    fresh = _placed_like(DecimalNumber(4.25, t2w={"4": "bold"}), number)
    regular = _placed_like(DecimalNumber(4.25), number)
    assert not _same_points(fresh, regular), "control: a bold 4 must differ from a regular one"
    assert _same_points(number, fresh), "set_value dropped t2w"


def test_set_value_keeps_t2c():
    number = DecimalNumber(3.5, t2c={".": RED})
    number.set_value(14.25)                      # another length: the dot is the third glyph now
    fresh = _placed_like(DecimalNumber(14.25, t2c={".": RED}), number)
    assert _styles(number) == _styles(fresh), "set_value dropped the t2c colours"
    assert number.submobjects[2].get_fill_color() == "#FC6255" and number.submobjects[0].get_fill_color() == "#FFFFFF"


def test_a_restyle_survives_set_value():
    plain = DecimalNumber(3.5).set_color(BLUE).set_opacity(0.5)
    plain.set_value(12.75)
    assert {(m.get_fill_color(), round(m.get_fill_opacity(), 4)) for m in plain.family_members_with_points()} == {("#58C4DD", 0.5)}
    coloured = DecimalNumber(3.5, t2c={".": RED}).set_color(BLUE)
    coloured.set_value(12.75)
    fills = [m.get_fill_color() for m in coloured.submobjects]
    assert fills == ["#58C4DD", "#58C4DD", "#FC6255", "#58C4DD", "#58C4DD"], f"t2c wins over the restyle: {fills}"


def test_set_value_keeps_the_style_keywords():
    number = DecimalNumber(3.5, joint_type="bevel", z_index=2, stroke_width=1.5)
    number.set_value(123.5)                      # more glyphs: the new ones are copies of the rebuild
    for member in number.family_members_with_points():
        assert member.joint_type == "bevel", "joint_type lost"
        assert member.z_index == 2, "z_index lost"
        assert np.isclose(member.get_stroke_width(), 1.5), "stroke_width lost"
    later = DecimalNumber(9.5).set_z_index(3).set_joint_type("bevel")
    later.set_value(10.5)                        # set after construction, and the digit count changes
    assert all(member.z_index == 3 for member in later.get_family()), "a later set_z_index must survive too"
    assert all(member.joint_type == "bevel" for member in later.get_family()), "the renderer reads this attribute"


def test_a_default_number_is_rebuilt_as_before():
    number = DecimalNumber(9.9, num_decimal_places=1, size=0.6)
    number.set_value(10.0)
    fresh = _placed_like(DecimalNumber(10.0, num_decimal_places=1, size=0.6), number)
    assert _same_points(number, fresh) and _styles(number) == _styles(fresh)


def test_become_carries_the_glyph_arguments():
    _require_font("Liberation Serif")
    number = DecimalNumber(1.0)
    number.become(DecimalNumber(2.0, font="Liberation Serif"))
    number.set_value(4.25)
    fresh = _placed_like(DecimalNumber(4.25, font="Liberation Serif"), number)
    assert _same_points(number, fresh), "become must hand over the font set_value uses"


# ---------------------------------------------------------------- counters


def test_counters_are_linear_by_default_as_in_gl():
    number = DecimalNumber(0)
    assert _values(ChangeDecimalToValue(number, 10), number) == [1.0, 2.5, 5.0, 7.5, 9.0]
    assert number.get_value() == 10.0


def test_counters_follow_their_rate_func():
    expected = [round(10 * smooth(alpha), 6) for alpha in ALPHAS]
    number = DecimalNumber(0)
    seen = _values(ChangeDecimalToValue(number, 10, rate_func=smooth), number)
    assert seen == expected, f"ChangeDecimalToValue: {seen}"
    number = DecimalNumber(10)
    seen = _values(CountInFrom(number, 0, rate_func=smooth), number)
    assert seen == expected, f"CountInFrom: {seen}"
    number = DecimalNumber(0)
    seen = _values(ChangingDecimal(number, lambda a: 10 * a, rate_func=smooth), number)
    assert seen == expected, f"ChangingDecimal: {seen}"
    number = DecimalNumber(0)
    _values(ChangeDecimalToValue(number, 10, rate_func=there_and_back), number)
    assert number.get_value() == 0.0, "there_and_back ends where it began"


def test_play_hands_its_rate_func_to_a_counter():
    number = DecimalNumber(0)
    seen = _values(ChangeDecimalToValue(number, 10), number, play_rate_func=smooth)
    assert seen == [round(10 * smooth(alpha), 6) for alpha in ALPHAS], f"play(rate_func=smooth): {seen}"
    number = DecimalNumber(0)
    assert _values(ChangeDecimalToValue(number, 10), number, play_rate_func=linear) == [1.0, 2.5, 5.0, 7.5, 9.0]


def test_time_span_is_applied_once():
    number = DecimalNumber(0)
    seen = _values(ChangeDecimalToValue(number, 10, time_span=(0.5, 1.0)), number)
    assert seen == [0.0, 0.0, 0.0, 5.0, 8.0], f"time_span=(0.5, 1): {seen} (GL: 0, 0, 0, 5, 8)"
    number = DecimalNumber(0)
    seen = _values(ChangeDecimalToValue(number, 10, time_span=(0.0, 0.5), rate_func=smooth), number)
    expected = [round(10 * smooth(0.2), 6), round(10 * smooth(0.5), 6), 10.0, 10.0, 10.0]
    assert seen == expected, f"time_span=(0, 0.5), smooth: {seen}"


def test_a_counter_refuses_a_mobject_without_set_value():
    from janim import Square

    try:
        ChangingDecimal(Square(), lambda a: 3 * a)
    except TypeError:
        return
    raise AssertionError("a Square has no value to count")


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK   {name}")
            except _Skipped as reason:
                print(f"SKIP {name}: {reason}")
            except Exception as error:
                failures += 1
                print(f"BAD  {name}: {type(error).__name__}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
