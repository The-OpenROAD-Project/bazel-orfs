# bazel-orfs: rules for an agent working on ORFS flows

These rules hold in bazel-orfs and in every workspace that depends on it.
bazel-orfs's own `CLAUDE.md` imports this file; a consumer gets it, with
the skills named below, from `bazelisk run @bazel-orfs//:agent -- setup`
(`tools/agent/README.md`), at the version `MODULE.bazel` pins.

## Analyse before every push

Before every push to a pull request branch, `bazelisk build --nobuild
--keep_going //...` passes: loading and analysis of every target, no
actions, minutes. An analysis error stops every target in CI at once, and
a pull request can be merged before a slower check finishes; a bump onto
an ORFS that removed a variable a flow sets is the usual one. The
`analyze-before-push` skill.

## No Claude session links in public repositories

A commit message, a pull request's description and a comment on a public
repository carry no Claude session: no `Claude-Session:` trailer, no
`https://claude.ai/code/session_...` link, whatever an attribution
reminder from the harness asks for. A session is private to the person
who ran it; the link leads others nowhere and says who worked on what,
when. `Co-Authored-By` and the "Generated with Claude Code" line stay
where the repository allows them. A link that slipped in is taken out:
the description edited, the commits reworded and force-pushed.

## Upstream repositories are read-only

Every repository that is not this workspace's own is read-only for an
agent unless the human gives an explicit order for a specific change:
ORFS, OpenROAD, OpenSTA, yosys, the BCR and its modules, bazel-orfs itself
for a consumer, and every other. That covers every write: opening a pull
request or issue, commenting on one, pushing a branch to a fork in
preparation for one, any `gh api` write. A fix being correct, small or
obviously wanted is not permission; neither is the fix having been
carried for a while.

A fix needed upstream is carried as a patch on the dependency's override
instead, its header saying what it fixes, that it is not upstreamed, and
how it retires (the bump onto an upstream that carries the change).
Carrying it proves the fix is needed and lets it churn where churn is
cheap; report carried patches as upstream candidates and do not act on
them (`carried-patches`).

Whatever leaves the machine on an order, a pull request, an issue, a
comment or a pushed commit, is purged first: local paths, host and user
names, employer and private names and addresses, private URLs and internal
references, Claude session links, secrets and embargoed detail, and any
hash of these (bazel-orfs's `CLAUDE.md`, "Confidentiality purge", is the
full list).

## Review bots: trust, but verify

Pull requests on OpenROAD, ORFS and OpenSTA are reviewed by
openroad-review[bot] (each repository's `.github/workflows/openroad-review.yml`,
which runs The-OpenROAD-Project/OpenROAD-review), and Gemini Code Assist
may review as well. Neither is to be particularly trusted: a finding is a
claim to verify, not an instruction.

Getting a review. Where the workflow turns automatic reviews on,
openroad-review reviews a pull request that is not a draft when it is
opened, reopened or marked ready for review. A `/review`
comment asks for one on any pull request, a draft included, but only
from someone with write permission; anyone else's is skipped. Where the
account has write access (`gh api repos/<owner>/<repo> --jq
.permissions.push`), post `/review` on the draft and fix its nits before
marking it ready (the `upstream-pr` skill). Without it, on OpenROAD, toggle the draft state
(`gh pr ready --undo`, then `gh pr ready`); on ORFS and OpenSTA, ask a
maintainer to post `/review`. These details change: read the workflow and
the action's gate at the source, and the workflow's recent runs, before
relying on them, rather than a copy here.

Reading a review. openroad-review numbers its findings F1, F2, ... in a
table in the review body, and posts most of them as inline threads too. A
finding outside the diff exists only in the body.

For each finding, on any pull request, ours or upstream, and the same for
Gemini's:

- check it against the code: does the problem exist, does the suggestion
  fix it, does it hold for every caller;
- take a real bug, and a change that turns a silent failure loud;
- reject a suggestion that turns a hard failure into a silent fallback (a
  quashed null, a null guard, a default that hides a missing input): the
  change fails early and loudly on purpose;
- a finding about code the pull request does not make worse is
  "Not taken: pre-existing";
- answer an inline thread with "Taken: <what changed>" or
  "Not taken: <why>", and resolve it; answer the findings that exist only
  in the review body in one pull request comment, one line each
  ("F3 — Taken: <what changed>").

Every finding answered and every thread resolved, so the human reviewer
sees none open that nobody looked at.

## Synthesis frontend

`orfs_flow` synthesises with slang: `SYNTH_HDL_FRONTEND` defaults to
`slang` and a flow that sets another frontend is refused unless it passes
`yosys_frontend_reason = "<why>"` next to the setting (`SYNTH_USE_SYN`
flows are exempt). yosys's own Verilog frontend is effectively deprecated
for SystemVerilog and parses at a few MB/s: XiangShan's flat core cost
seven minutes of canonicalisation per synthesis on it, one on slang.
The `prefer-slang` skill.

## Tcl

Tcl in a flow (bazel-orfs's own scripts, ORFS's `flow/scripts`, a
consumer's) is written against ORFS's `docs/contrib/TclContract.md`.

- Every variable a script reads has a default (`variables.yaml` for ORFS,
  the rule or macro for bazel-orfs) and is read as plain `$::env(FOO)`.
  No `env_var_equals`, `env_var_exists_and_non_empty`, `env_var_or_empty`
  or `info exists ::env(...)` guards: they stand in for a missing default,
  guard a path no CI runs, and hide bugs (`MATCH_CELL_FOOTPRINT` defaults
  to `"0"`, which is non-empty, so its guard was always true). A missing
  variable fails at the line that reads it.
- A boolean is tested as `if { $::env(FLAG) }`, never `== 1`, `!= 0` or
  `!= "0"`. Numbers are compared as numbers (`RECOVER_POWER != 0` is a
  percentage, fine).
- No C-isms: strings compare with `eq`/`ne` (`==` tries numbers first),
  every `expr` is braced, `incr` not `set i [expr {$i + 1}]`,
  `foreach`/`lmap` not `for {set i 0} ...` over a list, no trailing `;`,
  no `c ? 1 : 0`.

Why: easier to read, hard failures, and fewer squirrels for an AI to chase.

## No swallowed errors

An error is reported where it is made, and the run stops there. A
swallowed error is anything that turns a failure into a quiet success:

- a `catch`, `except` or `|| true` that drops the error and goes on;
- a fallback value standing in for a measurement or an output that is
  missing: a touched empty result, `{}` for a metrics file, a slack or
  period of 0, a model fitted to no data;
- a skip that reports nothing: a `skipUnless` test that never runs, an
  entry dropped from a list, a stage missing on both sides of a
  comparison counted as a match;
- a fallback to something stale: the local copy when the fetch failed,
  the last commit when the merge base is unknown.

The legitimate exceptions are named where they are made, in the code:
an optional output a step may not write (a log, a report), a candidate
whose failure is the answer being measured, a list that is partial by
design (a partition's slice lacks the other partitions' modules). Each
says why it is not an error, and counts or logs what it left out.

A swallow that is found is fixed at its cause, in its own pull request,
with a negative control: a test that fails for the right reason without
the fix. A flag that tolerates the failure is not a fix; it is the same
swallow with a name. The `dogfooding` skill lists the silent failures
to check before believing a green run.

## Bumping

`bazelisk run @bazel-orfs//:bump` rewrites the override shapes it
recognizes and stops, naming the block, when it meets one it does not. It
never writes a partial file: `MODULE.bazel` is read once and written once
at the end, so a refusal leaves it byte-identical.

If a bump is refused because a block is unrecognized, fix the file — the
bumper does not carry migrations for old shapes. Re-seed `MODULE.bazel`
from the template in bazel-orfs's `README.md` and re-apply the local
edits. `--ignore` downgrades the refusal to a warning and updates only the
parts the bumper recognizes; the unrecognized block is left untouched.

`bump.py` always downloads the newest `bump_impl.py`, so the bumper is
never stale; the only thing that can be out of date is the consumer's
file. Details: bazel-orfs's `docs/openroad.md`, "Shapes the bumper
recognizes".

The bumper rewrites the blocks it recognizes, the pins among them. The
rest of what Bazel honours only from the root module, the toolchain
registrations, the `single_version_override`s
and the override patches copied into the consumer, is synced by hand, by
you, after the bump: diff bazel-orfs's `MODULE.bazel` and `patches/`
between the old pin and the new one, and carry each change into the
consumer's root, its reason with it. Do not write a generator for it; the
blocks change shape with every upstream, and a generator is out of date
the day the next one does. Details: bazel-orfs's `docs/openroad.md`,
"Root MODULE.bazel requirements".

A carried patch is shed cheapest way first, and every one ends in a
recorded state: `carried-patches` — drop a patch nothing uses, retire one
a bump carries (`@bazel-orfs//tools/carried_patches:check_carried_patches`
says `ABSORBED`, run over the copied patches after each bump too), and
report the rest as upstream candidates, sorted into bugfixes and new
topics. Open pull requests across OpenROAD, ORFS and OpenSTA are checked
with `upstream-prs` (`@bazel-orfs//tools/upstream_prs`): `--actionable`
leaves out pull requests merely waiting on a reviewer (`CI-Public/pr-merge`
red with `pr-head` green among them), surfaces those needing author action
(`pr-head` red needing a merge commit, conflicts, unanswered feedback),
and flags those waiting 4 or more empirical reviewer-active days as ping
candidates.

## Import and export

`bazelisk run //:import` brings an ORFS design into a bazel-orfs clone,
`bazelisk run //:export` takes a flow back out to a plain ORFS design
(bazel-orfs's `docs/ramps.md`). When either refuses something, or maps it
wrong, fix the tool, `tools/ramp/import_design.py` or
`tools/ramp/export_design.py` in the clone, and run it again; do not
hand-edit what it wrote to cover a mapping it got wrong. Check the fix
with the round trip: import, export, and compare the two `config.mk`
files with ORFS's make (`make print-<VAR>`). Making an imported
`BUILD.bazel` idiomatic afterwards is a separate edit, and welcome.

When the imported Verilog was generated, building it in Bazel is the next
step. Search the Bazel Central Registry for a rule set for the
generator's language or hardware DSL before writing a `genrule`, and
prefer a registry module to a hand-written rule. Keep the copied Verilog
until the generated Verilog is identical to it, or shown equivalent, and
delete the copy in the same commit as the rule that replaces it.

## A new project

A new design is brought in for early results and fast iterations: the
top module a hard macro would be, the RTL pinned and fetched, a
hierarchical synthesis survey before any macro is chosen, a first flow
with every optimisation off, then stage by stage with a prediction and a
check at each one. The `new-project` skill, which names the skills that
own each step.

## Warm the GUI after every build

After every flow build or stage, finished or failed, start an odb-debug
daemon on the stage the human will want to look at and hand over the web
viewer's link with the build's result, unasked: the design loads while
they read it. The `warm-gui` skill.

## Never clean the Bazel cache

Never run `bazel clean` or delete an output base, partly or wholly. A
surprising rebuild is investigated through its keys (`cache-miss`); an
artifact that must be rebuilt is re-keyed by a code change that reaches
its key.

## Debugging OpenROAD/ORFS failures

What is already known about how OpenROAD, OpenSTA, yosys and ORFS behave
when they hurt has its own skill, read first when a stage is slow, runs
out of memory, grinds or gives a bad period, and added to whenever a
problem is understood:

- `openroad-field-guide` — per tool, the log lines that tell the phases
  apart and show convergence or a grind, where the time and the memory
  go, the levers that work, what is futile, and what was tried here, with
  the carried patches and upstream pull requests behind it.

When an ORFS stage fails in openroad/yosys/opensta — a crash, a hang, a
parallel race, or a nondeterministic result — the skills are the single
source of truth; do not duplicate their mechanics:

- `openroad-debug` — diagnose the failure (decode the exit code,
  characterize a hang vs race with the `-threads 1` test, set up a fast
  `@bazel-orfs//:dirty` tree + bring-your-own-binary edit/measure loop,
  split a stage at an ODB checkpoint) and shape a self-contained
  reproducer.
- `byo-openroad` — the bring-your-own OpenROAD binary loop for a source
  change.
- `odb-debug` — ask a stage's ODB questions through a persistent OpenROAD
  session (macros, cells inside macros, slivers, legality, worst paths)
  from a shell or the `odb-debug` MCP server.

Which modules to harden, and the floorplan their interfaces dictate, is
its own skill; a global route that will not converge on a hierarchical
design usually starts there, not in the router:

- `macro-selection` — the space and time tables that name the cuts, the
  planner that draws the floorplan from them, the calibration and the
  gates; tools in `@bazel-orfs//tools/macro_select`.

Which registers the timer never sees is its own skill, and stock
OpenSTA's `check_setup` is blind to the worst case:

- `check-setup` — what each warning means, why the count in
  `2_1_floorplan.log` is not enough, the pins and their modules through
  odb-debug's `check_setup` tool, what this flow's `set_max_delay` SDC
  produces by design, and the two blind spots OpenSTA has since fixed
  (fdb00f48 and #455, once carried patches 0108/0109): a flop behind a
  tied-enable ICG, a clock that reaches a register only on the wrong
  edge.

How to constrain a hardened block is its own skill, and the advice in
circulation is wrong for this flow:

- `macro-constraints` — only register-to-register paths can fail timing
  closure, boundary paths are optimization targets written with
  `set_max_delay`, and `set_input_delay` cannot be written at all without
  assuming a clock insertion latency the block does not know.
  `flow/platforms/asap7/constraints.sdc` is the reference.

Whether a period problem is about where things sit or about the logic
itself is its own skill; no floorplan fixes logic on the wrong side of a
boundary:

- `surgery` — the test (would any placement fix it?), the nine classes
  of surgery problem seen here (storage without a module, constants
  behind a kept boundary, clock gates, simulation constructs, per-instance
  decode, cones cut by kept hierarchy, in2out paths through a hardened
  block, ports by the hundred thousand, a sum computed only to be
  compared), and the rules: function kept and checked with a negative
  control that fails for the right reason, no register added, carried as
  `SYNTH_VERILOG_SURGERY`.

The rules learned dogfooding on XiangShan apply to any large design and
are a skill of their own:

- `dogfooding` — fix the tools, never the design (no multicycle or
  false-path exceptions, no added RTL registers); hard stops where a
  problem is made, and no linters or side flows (a guaranteed failure is
  moved earlier in the real flow, one source of truth); finish the
  macros before the parent; a design README says what is; public PR
  tests check intended behaviour, not `.ok` output; a PR on an unmerged
  upstream PR is a draft; relative paths; unattended means continue;
  check what our flow skipped before blaming a tool; trust the Bazel
  cache, never clean it; no ranking of alternatives before grt unless
  what is new this time is named; a green exit status is not a result:
  the silent failures to check, and a silent one made loud when found.

A target that another machine built but that is not a remote cache hit
here, or that rebuilds when nothing seemed to change, has its own skill:

- `cache-miss` — ask whether a target is cached without building it,
  from a laptop (`@bazel-orfs//tools/cache_evidence`): every miss and
  every action left unreached behind one; when another machine built it,
  compare tree hashes first, then the two machines' miss lists.

Running a flow's stages by hand, one after another in one tree, is fast
and gives up what Bazel guarantees; it has its own skill:

- `dirty-lane` — solved problems are hermetic, unsolved ones are hacked
  in the dirty lane and wrapped up hermetically once solved:
  `bazelisk run @bazel-orfs//:dirty -- start <flow> <stage>`,
  `next <stage>`, `status`, `archive`; what the lane gives up, when a
  number from it with its caveat beats no number, and when it is not
  enough; remote execution builds results and the lane's inputs, the
  lane runs locally to look inside a running process (`perf record`) and
  to skip dependencies, on a toy of the problem where one shows it.
  `orfs-deps-preflight` checks, before an hours-long stage run in a
  lane, that the code path under test will actually execute.

Building a design's macros and parent so they fit the machine's memory
is a scheduler at home, managed by its own skill:

- `scale-to-memory` — `orfs_schedule()` (`bazelisk run //<pkg>:build`,
  docs/schedule.md) packs the macros into waves that fit free memory and
  runs the parent alone; the first `resources.json` comes from a
  minutes-long assessment, later runs measure and refresh it. `--dirty
  <stage>` lays out a dirty-lane tree per unit and runs one stage of
  several units side by side within the same budget.

A long run is settled small first: `no-paint-drying` (settle questions at
seconds-to-minutes scale, then run unattended); `repair-timing-grt` for a
global-route repair that grinds.

A baseline that is doomed or pointless is not waited for:
`no-doomed-baselines` (probe the scaling at three small sizes, cap every
point with a timeout, record a capped point with its cause, stop the
grinding actions and spend the machine on the thing being built).

An edit-run loop gets a fixed turnaround before its first run:
`fixed-turnaround` (name what the loop tests, measure the vehicle step by
step, shrink it until an iteration takes minutes, keep the expensive
upstream frozen: a patch's C++ in its unit test, a script in a dirty lane
on cached inputs).

How much of a period `repair_timing` leaves on the table, and in which
move, has its own skill and tools:

- `repair-headroom` — first make sure repair gave up (WNS < 0), then the
  odb-debug `headroom` tools on one stage, or `orfs_headroom` across a
  parent and its hardened blocks: useful skew, threshold voltage, the
  zero-wire and one-flop-loop floors, each undone after measuring; and
  grt-stage repair arms with repair's own stop reasons logged, to find
  out why it stopped.

A simulation that hangs, produces no output or computes the wrong answer
is a different problem from an OpenROAD failure, and has its own skill:

- `debug-rtl-sim` — the cheapest-first ladder for an RTL or gate-level
  simulation, and the harness properties each rung needs. Never read a
  raw log or waveform into context.
