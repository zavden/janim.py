"""ManimGL's decimal animations (animation/numbers.py:14-63): a number changing along an alpha.

The counters ease with their `rate_func`, linear unless one is given: ManimGL
ignores the rate function here, so its counters are always linear (measured on
the fork, 2026-11-30), and ManimCE eases them with its default smooth. Janim
keeps GL's linear default and honours a rate function when one is given, to
the constructor or to `play`. `time_span` is applied once, by `interpolate`.
"""

from janim.core.bezier import interpolate
from janim.core.rates import linear

from .animation import Animation


class ChangingDecimal(Animation):
    def __init__(
        self,
        decimal_mob,
        number_update_func,
        *,
        suspend_mobject_updating=False,
        rate_func=linear,
        **kwargs,
    ):
        if not callable(getattr(decimal_mob, "set_value", None)):
            raise TypeError("ChangingDecimal animates a DecimalNumber")
        self.number_update_func = number_update_func
        super().__init__(
            decimal_mob,
            suspend_mobject_updating=suspend_mobject_updating,
            rate_func=rate_func,
            **kwargs,
        )

    def interpolate_mobject(self, alpha):
        # `interpolate` has already mapped the time span; one member, so no lag.
        self.mobject.set_value(self.number_update_func(self.get_sub_alpha(alpha, 0, 1)))


class ChangeDecimalToValue(ChangingDecimal):
    def __init__(self, decimal_mob, target_number, **kwargs):
        start_number = decimal_mob.get_value()
        super().__init__(decimal_mob, lambda a: interpolate(start_number, target_number, a), **kwargs)


class CountInFrom(ChangingDecimal):
    def __init__(self, decimal_mob, source_number=0, **kwargs):
        start_number = decimal_mob.get_value()
        super().__init__(decimal_mob, lambda a: interpolate(source_number, start_number, a), **kwargs)

