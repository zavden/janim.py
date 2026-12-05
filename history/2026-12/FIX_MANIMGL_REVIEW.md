# The fix-manimgl branch: what entered main, what did not, and why (2026-12-05)

Written by the coordinator of the review, on the Linux machine (Ryzen 7 9700X, discrete AMD GPU, RADV,
Mesa 26.2.8, Python 3.14.8). The owner asked for every decision to be written down with its reason; this file is
that record. The commits themselves carry the same reasons in more detail.

## 1 · What the branch was

`fix-manimgl` was 49 commits on top of `main` (`ef2c00b`), written on 2026-11-30 on another machine (Ryzen 5 5600G),
while some skills distilled from 3b1b's video code were being adapted to Janim. Each commit fixed a problem those
skills had worked around. Ten agents wrote them, one area each, with an instruction that matters for what follows:
the owner was not available, so they decided by themselves, under one rule from him ("avoid what fails by design").
The ManimGL they measured is the owner's fork, `manimgl_3b1b` (github zavden/manimgl_3b1b: upstream `fafa083`, the
post-WebGPU renderer, plus fixes to run 3b1b's videos). The messages call it "the fork at b73d53ff", a hash that is
not in its published history.

## 2 · How it was reviewed

- Three reviewers, one per area (the scene and composed animations; the renderer, compositor and effects; mobjects,
  geometry and numbers), and the coordinator for the eight documentation commits. Every finding a reviewer reported
  was run again by the coordinator before it was believed.
- References run, not remembered: ManimGL 1.7 (`manim_3b1b` at `08c5586e`, the version Janim ports), ManimGL master
  (`new_manimgl` at `9d57bcf9`), the owner's fork (`manimgl_3b1b` at `014db0f2`) and ManimCE 0.22.0.
- Tests at the branch's head: 28 of 29 files green. The red one, `test_hull_norms`, asserted that BLAS and the
  written-out norm agree "on this machine": true on the 5600G, false here (424 of 4000 differ: OpenBLAS picks another
  kernel on Zen 5 with AVX-512), which is the very reason the commit was right. Run against `ef2c00b`, 17 of the 19
  new test files go red, as they should (`test_z_index` pins a design and is green on both). The 10 older files are
  green on both, and the branch edits none of them.
- Frames (the harness, 640×360 at 10 fps, all 140 example scenes): 113 identical, 27 different. The 26 scenes the
  commit messages predicted are all among them, and the affected scenes, sealed at 12 points of the chain, move
  exactly at the commits that claim them. The one surprise, `Formulas` (one pixel by one level), was bisected to the
  draw-order commit. Whole render time unchanged (129.5 s against 128.9 s).

## 3 · The verdicts

35 commits were right as written. Eight needed a correction (section 5). Five were design changes the owner had not
been asked about, decided as follows.

### 3.1 Draw order member by member (`3417653`, with `744576b`): kept

Inside a run of a group, each member's fill is now drawn before its stroke; before, a run drew all its fills and
then all its strokes, so an earlier member's stroke landed on a later member's fill (a grouped halo darkened its
text; the outline of a card showed through the card laid over it).

Why it stays: ManimCE draws member by member, and so does ManimGL's WebGPU renderer (upstream, not only the fork: its
`can_follow` lets members share a drawing only when they have no fill or were grouped with `draw_fills_together`).
ManimGL 1.7's order is a side effect of its batched winding canvas, not a stated design. The cost, measured here on
400 filled and stroked squares rotating at 1280×720, is +0.7 %.

What it costs: Janim.jl had GL 1.7's order, so it ports the same change in this round. And the owner's approved
videos, if re-rendered, change in the arcade sprites: each piece now covers the ink of the piece under it, so the
boss loses its shoulder line and the ship its fuselage outline. Keeping their approved look is a change to the
projects' `kit/arcade.py`, not to the engine.

### 3.2 `number.animate.set_value(n)`: morphs, as before (`ee2abca` reverted)

The branch made it count. ManimGL 1.7, the owner's fork, ManimCE 0.22 and Janim.jl all morph the glyphs; counting
cost 2.27 ms per frame against 0.029 ms; and counting already has its names (`ChangeDecimalToValue`, an updater with
`set_value`). Janim.py should not differ from all three references in a line any Manim student writes. What was
really wrong is fixed instead: after the morph the number ends as `DecimalNumber(n)` (its value, its string and its
glyph count), which `ef2c00b` did not do.

### 3.3 `play(..., lag_ratio=x)` on a group: does nothing, as in ManimGL (the lag part of `c6e07bd` reverted)

The branch made a lag_ratio written by `play` rebuild a group's timings. ManimGL 1.7, the fork and ManimCE all ignore
it, and the rebuild reached every animation that is a group inside: with `lag_ratio=0.5`, Flash's lines staggered,
Broadcast's rings were re-timed, and `ShowPassingFlashWithThinningStrokeWidth` went from 1 s to 2 s. 3b1b's code passes
a lag_ratio to `play` 63 times, 44 of them next to other animations, where the lag is meant for those. With it went
`77ff9fc` (it only patched the Succession case) and the lag part of `d3e3b5f`. Kept: the group's `time_span`, which
ManimGL master honours since `b44ba3d4` and which 3b1b's code relies on (`LaggedStartMap(..., time_span=...)`).

### 3.4 A Succession brings each animation's mobject at its turn (`5ec1042`): kept

ManimGL adds the whole group when the play begins, so the mobjects of later turns sat on the stage at full opacity
before their turn, vanished, and faded in again (11 such moments in the approved videos). ManimCE adds each one at its
turn, and so does Janim now; every turn also begins and finishes in order, even a turn shorter than a frame.

### 3.5 A gradient with `direction=`: kept, with a linear ramp (`e1bc405` changed)

The branch's ramp mixed the colours by squares (ManimGL 1.7's `interpolate_color`), so a black-to-white ramp rendered
as 255·√t, about 180 half way. ManimGL master, where the option comes from, mixes the fill gradient linearly in its
shader, and ManimCE measures 13/64/128/191/242 at t = .05/.25/.5/.75/.95; the two lessons that use it want a luma
ramp. Along a direction the colours now mix linearly; without `direction=` nothing changed (per-point gradients keep
ManimGL 1.7's squares, which rainbow strokes rely on).

## 4 · The eight corrections

| Commit corrected | What was wrong | Correction |
|---|---|---|
| `46bdcfa` | ComplexPlane's "i" and "-i" about 0.1 left of where ManimGL 1.7 draws them (GL's `get_center()` is a view of the box, so its recentring moves nothing) | not recentred; corner placement like every label |
| `e9bb08a` | `cloud.match_style(Square())` raised; a cloud refused flat point lists that paths accept | match_style takes colour and opacity, no outline; one rule (`point_rows`) for every point entry |
| `d3e3b5f` | a matching transform begun twice copied its hidden source: transparent copies | no re-copy while hidden |
| `5a4f297` (and `5ec1042`) | `Transform(tex["x"], VGroup(3 squares))`: the members begin added were never drawn | the staging rule runs again after `begin` |
| `a46436d` | a skipped play finished before ticking the updaters: 1.6 instead of the full render's 0.6 | interpolate to 1, tick, finish (ManimGL 1.7's order); docs say the skip saves little with many updaters |
| `5af66bb` | every default `VHS()` lost half its colour smear (its default intensity is 0.5) | default `chroma_bleed` 0.30: a default VHS() smears as before |
| `58933ab` | a test asserted a property of one machine | it prints how many norms differ here |
| `5d37324` | "as in CE and GL": GL 1.7 sorts only the roots, when added | the text says which ManimGL |

Smaller ones went with them: `render_frame_motion`'s docstring says which updaters stay on the video's timeline (those
additive in dt), the no-layer warning points at the play's line from a Succession turn too, and the tests no longer
cite labels and a hash that only existed on the other machine.

## 5 · Frames after the corrections

Against the branch's head, five scenes move, as predicted before sealing: TrackMatte and LumaMask (the linear ramp:
the dark end hides more, the middle is up to 64 levels darker) and VHSLesson, EffectsGallery and BroadcastScene (they
give an explicit intensity and the default chroma_bleed, so their smear doubles: 0.27 and 0.24 against 0.15 before the
branch, the master dial doing its job). Everything else is identical.

## 6 · Left open (TODO.md)

- `ax.get_graph_label` centres its label on the curve point plus `buff`·direction; ManimGL and ManimCE place it beside
  the point (`next_to`). The other machine filed it as "by design"; it waits for the owner.
- `render_frame(S, k / fps)` draws two frames and returns the later one when the clock lands one ulp short of the grid
  time (27 % of the k/30). A patch exists on the other machine; it moves the preview frame of 24 lessons.
- A group's own `rate_func` and Succession's even slices (already in TODO.md, as ManimGL; ManimCE differs).

## 7 · Janim.jl

The owner asked for the same round in Julia, and it was ported the same day: Janim.jl's branch `fix-manimgl`, its
record in Janim.jl's `history/2026-12/FIX_MANIMGL_ROUND.md`. Every bug of this list that Janim.jl shared is fixed there
the same way and under the same decisions; what did not apply (Janim.jl has no Riemann rectangles, no `time_span`, no
`lag_ratio` in `play!`, no settable `width`) is said item by item. The parity of the two libraries, measured on their
frame harnesses: of the 109 example files that hold one scene in both, 85 gave byte-identical frames in both before the
round and the same 85 after it, and 14 of those are scenes the round changed (the Succession, the draw order, the
effects, the wide blur, VHS, the linear ramp, the dash tips): both libraries moved them to the same new pixels.
