"""`janim.ode.step` by a dt that does not move t is a no-op.

Run it directly (`python tests/test_ode_step.py`) or with pytest. No GPU.

Julia's `step!(integ, 0.0, true)` adds a tstop at the current t; the next
`step!` cuts dt to 0 to reach it. Before the first accepted step that is
`DtLessThanMin` and the integrator never moves again; later it inserts a
zero-length step that changes the rest of the run. Measured on Julia 1.12.6,
SciMLBase 3.41.0, OrdinaryDiffEqTsit5 2.1.2 (2026-11-30): a pendulum
(`reltol = abstol = 1e-10`) stepped 30 times by 1/30 ends at the numbers
below; with a `step!(integ, 0.0, true)` first it stays at t = 0 with
retcode DtLessThanMin; with one after the tenth step it ends at
u = [-1.3102882476257396, -4.255280464865405] with 172 accepted steps.
Janim does what the call means: nothing. Every step that moves t keeps
Julia's numbers to the last bit (the first test).
"""
import sys
import warnings

from janim.math import sin
from janim.ode import ODEProblem, Tsit5, init, step

# Julia 1.12.6 / OrdinaryDiffEqTsit5 2.1.2, printed with full precision.
JULIA_T = 0.9999999999999999
JULIA_U = [-1.3102882476251283, -4.255280464865814]
JULIA_NACCEPT = 154


def _pendulum(du, u, p, t):
    du[0] = u[1]
    du[1] = -9.8 * sin(u[0])


def _integrator():
    return init(ODEProblem(_pendulum, [2.3, 0.0], (0.0, 1e4)), Tsit5(), reltol=1e-10, abstol=1e-10)


def _run(extra=None, stop_at_tdt=True):
    """30 steps of 1/30; `extra` maps a step index to a dt stepped just before it."""
    extra = extra or {}
    integ = _integrator()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for i in range(30):
            if i in extra:
                step(integ, extra[i], stop_at_tdt)
            step(integ, 1 / 30, stop_at_tdt)
    return integ, [str(w.message) for w in caught]


def _state(integ):
    return (integ.t, integ.u.tolist(), integ.retcode, integ.nf, integ.naccept, integ.nreject)


def test_positive_steps_are_julias_to_the_last_bit():
    integ, caught = _run()
    assert caught == [], caught
    assert integ.t == JULIA_T, integ.t
    assert integ.u.tolist() == JULIA_U, integ.u.tolist()
    assert integ.naccept == JULIA_NACCEPT, integ.naccept
    assert integ.retcode == "Success", integ.retcode


def test_zero_step_before_the_first_step_does_nothing():
    reference, _ = _run()
    integ, caught = _run({0: 0.0})
    assert caught == [], f"warnings: {caught}"
    assert integ.retcode == "Success", f"retcode {integ.retcode}, t = {integ.t}"
    assert _state(integ) == _state(reference), (_state(integ), _state(reference))


def test_zero_step_in_the_middle_does_nothing():
    reference, _ = _run()
    integ, caught = _run({10: 0.0})
    assert caught == [], f"warnings: {caught}"
    assert _state(integ) == _state(reference), (_state(integ), _state(reference))


def test_a_dt_below_the_resolution_of_t_does_nothing():
    reference, _ = _run()
    integ, caught = _run({10: 1e-30})
    assert caught == [], f"warnings: {caught}"
    assert _state(integ) == _state(reference), (_state(integ), _state(reference))


def test_zero_step_without_a_tstop_does_nothing():
    """Control: without `stop_at_tdt` a zero step never added a tstop."""
    reference, _ = _run(stop_at_tdt=False)
    integ, caught = _run({0: 0.0, 10: 0.0}, stop_at_tdt=False)
    assert caught == [], f"warnings: {caught}"
    assert _state(integ) == _state(reference), (_state(integ), _state(reference))


def test_a_step_backward_still_raises():
    integ = _integrator()
    step(integ, 0.1, True)
    try:
        step(integ, -0.05, True)
    except ValueError as error:
        assert "backward" in str(error), error
    else:
        raise AssertionError("a negative dt was accepted")
    assert integ.t == 0.1, integ.t


def test_an_unguarded_updater_runs_the_whole_scene():
    """The registration call passes dt = 0; the simulation must still run."""
    from janim import Scene, VMobject, animation_map

    holder = {}

    class Unguarded(Scene):
        def construct(self):
            integ = _integrator()
            holder["integ"] = integ
            rod = VMobject()
            rod.add_updater(lambda m, dt: step(integ, dt, True))
            self.add(rod)
            self.wait(1.0)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _, frames = animation_map(Unguarded, fps=30)
    integ = holder["integ"]
    messages = [str(w.message) for w in caught if "Aborting" in str(w.message)]
    assert messages == [], messages
    assert integ.retcode == "Success", integ.retcode
    assert abs(integ.t - frames / 30) < 1e-9, (integ.t, frames)


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except AssertionError as error:
                failures += 1
                print(f"BAD {name}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
