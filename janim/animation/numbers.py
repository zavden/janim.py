"""ManimGL's decimal animations (animation/numbers.py:14-63): a number changing along an alpha.

The counters ease with their `rate_func`, linear unless one is given: ManimGL
ignores the rate function here, so its counters are always linear (measured on
the fork, 2026-11-30), and ManimCE eases them with its default smooth. Janim
keeps GL's linear default and honours a rate function when one is given, to
the constructor or to `play`. `time_span` is applied once, by `interpolate`.
"""

from janim.core.bezier import interpolate
from janim.core.rates import linear

from .animation import Animation, animation_copy
from .transform import _AnimationBuilder, _MethodAnimation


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


# Method names whose presence in a `.animate` chain makes the number count.
# `set_number` is `set_value` under another name, so it reports "set_value".
_COUNTING_METHODS = ("set_value", "increment_value")


class _DecimalAnimationBuilder(_AnimationBuilder):
    """`number.animate`: a chain that sets the value counts instead of morphing the glyphs."""

    def build(self):
        if any(getattr(method, "__name__", None) in _COUNTING_METHODS for method in self.methods):
            return _CountingMethodAnimation(self.mobject, self.methods, **self.anim_args)
        return super().build()


class _CountingMethodAnimation(_MethodAnimation):
    """What `number.animate.set_value(n)` plays: the number COUNTS.

    Every frame shows the digits of the interpolated value, each built by
    `set_value` as an updater would build them, while what the rest of the
    chain changed (position, size, colour, opacity) blends from the start to
    the eager target. The value moves with the rate function, as any
    `.animate` does (smooth by default). The first frame is the number as it
    was and the last one is the target itself.
    """

    def begin(self):
        self.target_copy = self.create_target()
        self.starting_mobject = animation_copy(self.mobject)
        self.families = [(self.mobject, self.starting_mobject, self.target_copy)]
        self.animatable = [True]
        self.mesh_batch = None
        self._begin_updates()
        self.interpolate(0.0)
        return self

    def interpolate_mobject(self, alpha):
        alpha = self.get_sub_alpha(alpha, 0, 1)
        start, target = self.starting_mobject, self.target_copy
        if alpha == 0 or alpha == 1:
            self._show(start if alpha == 0 else target)
            return
        value = start.value + alpha * (target.value - start.value)
        # The same digits twice, once where the number starts and once where the
        # target ends: two equal families, blended as any Transform blends.
        first = start.copy().set_value(value)
        second = target.copy().set_value(value)
        first.align_data(second)
        frame = first.copy()
        for mob, start_mob, end_mob in zip(frame.get_family(), first.get_family(), second.get_family()):
            self.interpolate_submobject(mob, start_mob, end_mob, alpha)
        self._show(frame)

    def _show(self, state):
        if len(self.mobject.submobjects) != len(state.submobjects):
            self.mobject.set_submobjects([child.copy() for child in state.submobjects])
        self.mobject.become(state)
