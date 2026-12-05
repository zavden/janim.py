"""ManimGL time windows and lazy, equally sliced succession."""

from janim.core.bezier import integer_interpolate
from janim.core.mobject import Group, VGroup, VMobject
from .animation import Animation, clip, prepare_animation


class AnimationGroup(Animation):
    """Distribute the group's clock; suspension applies only to children.

    Like ManimGL's composition overrides, this lifecycle does not use the
    base animation's updater suspension. Its `time_span` places the whole
    group in the play's clock, as ManimGL's does; its `rate_func` is not
    applied (ManimGL's is not either): each child keeps its own. A
    `lag_ratio` written after construction (`play(group, lag_ratio=x)`)
    rebuilds the timings as if it had been given here.
    """
    def __init__(self, *animations, lag_ratio=0.0, run_time=-1.0, **kwargs):
        self.animations = [prepare_animation(anim) for anim in animations]
        self._build_timings(lag_ratio)
        self._natural_run_time = run_time < 0
        mobs = [anim.mobject for anim in self.animations]
        group = VGroup(*mobs) if all(isinstance(mob, VMobject) for mob in mobs) else Group(*mobs)
        super().__init__(
            group,
            lag_ratio=lag_ratio,
            run_time=self.max_end_time if run_time < 0 else run_time,
            **kwargs,
        )

    def _build_timings(self, lag_ratio):
        self.anims_with_timings = []
        time = 0.0
        for anim in self.animations:
            end = time + anim.get_run_time()
            self.anims_with_timings.append((anim, time, end))
            time = time + float(lag_ratio) * (end - time)
        self.max_end_time = max((end for _, _, end in self.anims_with_timings), default=0.0)

    def update_rate_info(self, run_time=None, rate_func=None, lag_ratio=None):
        if lag_ratio is not None and float(lag_ratio) != self.lag_ratio:
            self._build_timings(lag_ratio)
            if self._natural_run_time:
                self.run_time = self.max_end_time
        if run_time is not None:
            self._natural_run_time = False
        return super().update_rate_info(run_time, rate_func, lag_ratio)

    def set_run_time(self, value):
        self._natural_run_time = False
        return super().set_run_time(value)

    def begin(self):
        for anim in self.animations:
            anim.begin()
        self.interpolate(0.0)
        return self

    def interpolate(self, alpha):
        time = self.time_spanned_alpha(alpha) * self.max_end_time
        for anim, start, end in self.anims_with_timings:
            duration = end - start
            anim.interpolate(0.0 if duration == 0 else clip((time - start) / duration))
        return self

    def finish(self):
        self.interpolate(1.0)
        for anim in self.animations:
            anim.finish()
        return self

    def clean_up_from_scene(self, stage):
        for anim in self.animations:
            anim.clean_up_from_scene(stage)
        return self


class LaggedStart(AnimationGroup):
    def __init__(self, *animations, lag_ratio=0.05, **kwargs):
        super().__init__(*animations, lag_ratio=lag_ratio, **kwargs)


class LaggedStartMap(LaggedStart):
    """`kwargs` go to every animation; `time_span`, like `lag_ratio` and
    `run_time`, belongs to the group (ManimGL's, since August 2026)."""
    def __init__(self, animation_class, group, *, lag_ratio=0.05, run_time=2.0, time_span=None, **kwargs):
        children = list(group)
        if not children:
            raise ValueError("LaggedStartMap needs a group with children")
        super().__init__(
            *(animation_class(child, **kwargs) for child in children),
            lag_ratio=lag_ratio,
            run_time=run_time,
            time_span=time_span,
        )


class Succession(AnimationGroup):
    """Lag 1, begun lazily, in equal slices of its clock (as ManimGL).

    Each animation begins when its turn comes, which is where it snapshots,
    and a mobject it brings that the scene does not hold yet appears then
    too: `play` adds only the first animation's mobjects, and the scene it
    binds (`stage`) adds the rest turn by turn. A turn shorter than a frame,
    or a whole Succession skipped by `render_from`, still begins and
    finishes every animation, in order.
    """
    def __init__(self, *animations, **kwargs):
        super().__init__(*animations, **{"lag_ratio": 1.0, **kwargs})
        self.active = None
        self.stage = None

    def update_rate_info(self, run_time=None, rate_func=None, lag_ratio=None):
        # The turns follow one another whatever the lag: a lag_ratio handed to play is the
        # lag of play's other animations and does not re-time this one (nor does GL's).
        return super().update_rate_info(run_time, rate_func, None)

    def begin(self):
        if not self.animations:
            raise ValueError("Succession needs at least one animation")
        self.active = 0
        self.animations[0].begin()
        return self

    def _turn_to(self, index):
        if index < self.active:
            # Driven backwards (a cycling updater): begin that one again.
            self.animations[self.active].finish()
            self.animations[index].begin()
            self.active = index
            return
        while self.active < index:
            self.animations[self.active].finish()
            self.active += 1
            if self.stage is not None:
                self.stage._add_animated(self.animations[self.active])
            self.animations[self.active].begin()
            if self.stage is not None:
                # what begin padded a view of parts with is drawn, as in play
                self.stage._add_animated(self.animations[self.active])
                # what the turn builds for itself (an outline, a copy) joins a layer now, not before
                self.stage._show_companions(self.animations[self.active])

    def interpolate(self, alpha):
        index, sub_alpha = integer_interpolate(0, len(self.animations), self.time_spanned_alpha(alpha))
        self._turn_to(index)
        self.animations[index].interpolate(sub_alpha)
        return self

    def finish(self):
        if self.active is None:
            raise RuntimeError("Succession.finish requires begin first")
        self._turn_to(len(self.animations) - 1)
        self.animations[self.active].finish()
        return self

    def clean_up_from_scene(self, stage):
        self.stage = None
        return super().clean_up_from_scene(stage)


def leaf_animations(animation):
    """The animations whose mobjects `play` adds when it begins: of a
    Succession only the first, the others bring theirs at their turn."""
    if not isinstance(animation, AnimationGroup):
        return [animation]
    children = animation.animations[:1] if isinstance(animation, Succession) else animation.animations
    return [leaf for child in children for leaf in leaf_animations(child)]


def bind_stage(animation, stage):
    """Hand every Succession in the tree the scene that adds its later mobjects."""
    if isinstance(animation, Succession):
        animation.stage = stage
    if isinstance(animation, AnimationGroup):
        for child in animation.animations:
            bind_stage(child, stage)
    return animation
