# Open items

What is known to be unresolved at version 1.0.0 (2026-10-22). Each entry says
what is wrong, where it lives and what settling it would take. Most of them
were found while porting to macOS and Windows and re-checking Linux; the
guides that record those sessions are in [`history/2026-10/`](history/2026-10/).
An item leaves this file when it is settled.

## Documentation and examples

- **Motion blur in video is described but does not exist.** `Scene` takes no
  `motion_blur` or `shutter` and the CLI rejects `--motion-blur`; what exists
  is `render_frame_motion`, which averages several exposures into one frame.
  The lessons in `examples/tutorial/c3_05_motion_blur/` still narrate the
  in-video version, and the headers of `examples/demo/10_motion_blur.py` and
  `12_motion_blur.py` explain the substitution at length. Either bring the
  feature back or rewrite the lessons.
- **Fonts the README does not install.** `c1_03_groups_and_text/03_text.py`
  (and its `scenes.py`), `c3_05_motion_blur/05_physics_warning.py` and
  `06_cli_and_farm.py` ask for Liberation Serif and Liberation Mono; the
  README names them under Requirements and in the Windows section, but the
  `dnf`/`apt`/`brew` lines only install DejaVu (`liberation-fonts`,
  `fonts-liberation` and `font-liberation` would do).
  `examples/demo/12_motion_blur.py` asks for «Fredoka Expanded», which no
  platform ships by default, so that demo fails on Windows and macOS (and on
  any Linux without the font). Options: install lines, substitute DejaVu, or
  ship the fonts (both families are published under the SIL Open Font
  License).
- **The clone line still says `<user>`.** Both READMEs clone
  `https://github.com/<user>/Janim.py.git` and then `cd Janim.py`; the
  repository is `zavden/janim.py`, so the directory a clone creates is
  `janim.py`.
- **`apt install python3.14` does not work on Debian 13.** Trixie has no
  `python3.14` package (forky/sid and Ubuntu 26.04 do). The uv note below
  the command covers the case, but the line itself fails as written.
- **Two languages.** The READMEs come in both; `docs/*.md` and
  `examples/demo/README.md` are Spanish; the code, `llms.txt` and the
  tutorial's README are English. Decide the policy for the documentation.

## Behaviour and performance

- **`ShowCreationThenDestruction` stays on the stage, collapsed.** It is a
  `ShowCreation` with `there_and_back`, not a remover, so after it the
  mobject is still in the scene with every point on its start: invisible,
  and a later `add` shows nothing. In ManimGL it is a `ShowPassingFlash`
  (`indication.py:284`), a remover whose `finish` puts the path back whole as it
  leaves. `ShowCreationThenDestructionAround` already leaves (2026-11-22);
  making the plain one GL's changes an existing name, so it waits for a
  decision. Janim.jl has the same item.
- **`Succession` slices its time evenly; a group ignores its `rate_func`.**
  Both as ManimGL (GL even computes each animation's start and end, then
  slices by count). ManimCE 0.22 gives each animation of a `Succession` its
  own `run_time` and warps a group's clock with the group's `rate_func`
  (`linear` by default). Scenes already time beats on the even split
  (`Succession(Wait(x), FadeIn(m, run_time=0.4))` starts the fade at half the
  total, not at x) and pass `rate_func=` to `play(LaggedStart(…))` expecting
  it on the members, where today (as in ManimGL) it is applied nowhere, so
  either change moves existing frames: it waits for a decision.
- **`get_graph_label` centres its label on the curve.** `ax.get_graph_label`
  moves the label's centre to the curve point plus `buff`·`direction`
  (`janim/core/axes.py`), so a wide label sits on the curve. ManimGL 1.7 puts
  it beside the point, along the curve's upward normal (`next_to`, then
  `shift_onto_screen`), and ManimCE beside it in the given direction. The
  round of 2026-11-30 filed it as a trap by design (`llms.txt`, "By design");
  following GL changes where every existing label sits: it waits for a
  decision.
- **`render_frame` on an exact grid time can return the next frame.**
  `render_frame(S, k / fps)` draws two frames when the clock lands one ulp
  short of `k / fps` and returns the later one (`render_frame(S, 0.5)` at 30
  fps draws frames 15 and 16 and returns 16; 27 % of the k/30 by the count of
  2026-11-30), so `n=1` in `render_frame_motion` equals `render_frame` slightly
  off the grid. A fix was written on 2026-11-30 and not applied: by that
  count it moves the preview frame (`PREVIEW_T`) of 24 lessons. It waits for
  a decision.
- **The farm does not speed up simulation-bound scenes.** `-j N` renders
  segment k in its own process, but every process simulates the scene from
  t = 0 to the end of its segment (the updaters run for every frame; only the
  segment's frames are drawn), so the last process simulates everything and
  the N together repeat the simulation (N + 1)/2 times. `07_text_mask` at
  1080p60 took 85 s with `-j 4` against 44 s in one process, before its
  updater moved to arrays. Snapshots of the simulation state at the segment
  boundaries (the checkpoint mechanism behind `render_from`) would fix it.
- **A per-backend switch in the renderer.**
  `_MERGE_MESH_DRAWS = BACKEND != "Metal"` (`janim/backend/wgpu/render.py`):
  on Metal, merging the meshes into one `draw_indexed` moved the last bit of
  the lighting, so Metal draws them one by one. Understand why before another
  backend needs the same switch.
- **No CPU route on macOS.** `JANIM_HEADLESS=1` fails with the adapter list
  on Metal, because there is no lavapipe or WARP equivalent there. By design,
  but the error could say so.
- **Routes differ by a pixel at some edges.** Frames are reproducible within
  a route (RADV, lavapipe, Metal, DX12, WARP), not across them. Reference
  hashes, when they exist, have to be per route.

- **The typing cursor follows each glyph's height.** `TypeWithCursor` and
  `UntypeWithCursor` place the cursor with `next_to(glyph, RIGHT)`, so it
  rises and drops with the glyphs (a «g» pulls it down). CE keeps the
  cursor's own height (`keep_cursor_y=True`) and hides it until the first
  glyph. Only `c4_02_animation_zoo/01_composed_animations.py` uses them, so
  changing it now moves the frames of that lesson alone.

## Janim.py against Janim.jl

- **`Tex` glyph spacing.** Janim.py composes formulas with LaTeX's kerning;
  Janim.jl's default route (MathTeXEngine) spreads the glyphs. That alone
  makes demos `02`, `05` and `06` differ between the two libraries, while
  `01`, `03`, `04`, `07`, `10` and `11` are frame-identical on Linux and
  macOS (`08` and `09` differ only because their on-screen text names the
  language). The decision belongs to Janim.jl.
- **Comparing mp4s across the libraries measures the encoder.** Janim.py
  writes through the `PATH`'s ffmpeg (x264 core 165 on Fedora and Homebrew);
  Janim.jl through FFMPEG_jll's (core 164). `11_chase_camera` differs in 28
  frames at 54–58 dB with identical raw frames. Compare raw frames (the
  `frame_tap` harness), or pin the encoder on both sides.

## Testing and release

- **No frame-regression suite ships with the repository.** `tests/test_*.py`
  cover the libm, the surfaces, `Code` and the course-4 objects, and the
  per-frame SHA-256 harness that verified every port (every example and demo
  at 640×360 and 10 fps, through `Scene(..., frame_tap=...)`;
  `history/2026-10/LINUX.md`, §6) now ships as
  `skills/janim-tests/scripts/frame_hashes.py` (`seal`, `compare`). What is
  missing is the reference: stored per-route hashes and a `tests/` entry point
  that compares against them, run on the three platforms.
- **Not on PyPI.** Installation is a clone plus `scripts/bootstrap.sh`, which
  pins exact versions in `.venv/`. Decide whether to publish a wheel; the
  `[tool.janim.bootstrap]` dependencies would need a home in the metadata.
- **Keep `__version__` and `pyproject.toml` in sync.** They disagreed
  (`0.0.0` against `0.1.0`) until 1.0.0; a single source
  (`importlib.metadata` or a check) would stop it recurring.
- **`examples/assets/linux.svg` has mixed line endings** (90 CRLF lines out
  of 91). Harmless; normalize it or declare it in `.gitattributes`.
