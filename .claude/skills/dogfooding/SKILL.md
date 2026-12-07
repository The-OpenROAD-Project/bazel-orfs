---
name: dogfooding
description: >-
  The standing rules learned building XiangShan with bazel-orfs, for any large design: fix
  the tools and never the design (no multicycle or false-path exceptions, no added RTL
  registers); hard stops where a problem is made, and no linters or side flows: a guaranteed
  failure is moved earlier in the real flow, one source of truth; finish the macros before the parent; a
  design README says what is; public PR tests check intended behaviour, not golden .ok
  output; a PR on an unmerged upstream PR is a draft; choices in the flow script, facts in
  the .odb; relative paths; unattended means continue; Chesterton's fence, check
  what our flow skipped before blaming a tool; watch a run that grinds past its expected
  time; test script changes for the parent in a dirty lane on cached blocks, the full
  build is the final dress rehearsal; trust the Bazel cache and never clean it, re-key
  an artifact by a code change that reaches its key; a moratorium on ranking alternatives
  before grt unless what is new this time is named; a green exit status is not a result,
  check the silent failures and make one loud when it is found. Use before proposing a fix for a timing or flow problem found
  on a big design, before writing a design README or status, before opening a PR that
  depends on another, before writing a test for a public PR, and when a result
  contradicts a green build or run.
---

> **Repo**: Run from bazel-orfs or any workspace that depends on it. Rules learned building XiangShan with bazel-orfs; they apply to any large design.

The standing rules from dogfooding bazel-orfs on XiangShan. A rule learned on one machine is written here, in a pull request, or it is not shared: a local memory reaches no other machine or session.

ARGUMENTS: $ARGUMENTS

## 1. Fix the tools, not the design

When a timing or flow problem comes from the tools, fix the tools. Never:

- write an SDC exception (`set_multicycle_path`, `set_false_path`) to hide it: an exception is a claim about the design's behaviour that nothing checks, and a wrong one fails in silicon while the flow reports clean (a `set_false_path` peel inside a thrown-away timing session is a measurement, not an exception: `odb-debug`, "Outliers or a mass");
- change the RTL to add a register or a cycle of latency: that is a behaviour change the designers did not specify and verification did not cover.

What is allowed: a fix in OpenROAD, yosys or ORFS (carried here as a patch until upstream takes it); a flow hard stop (rule 2); an equivalence-preserving mapping, such as a behavioural clock-gate module mapped onto the platform's ICG cell, and more generally checked surgery that keeps function (logic moved across a boundary, storage given a module): the `surgery` skill says when a problem is one. Upstream RTL patches are for functional bugs only.

Example: XSCore's Frontend measured 14.1 ns alone, its worst path ending at XiangShan's behavioural `ClockGate` latch. The fix for the latch is a mapping onto the ICG cell (`xs_icg.ys`), not a multicycle path on the enable and not a register per SRAM bank. The other 8 ns turned out not to be a tool bug at all: see rule 10.

## 2. Hard stops where the problem is made

A stage that produces a broken result refuses, and names the cause, instead of passing it on to fail hours later somewhere else. Threshold on how bad, not how many, and print the worst offenders:

- cells left with no row under them after global placement (the legaliser's `initialSnap` then walks for hours);
- gross slew left by `repair_design`: a net whose loads span a millimetre under one driver;
- a block abstracted before its own clock tree, whose clock pin then carries the whole unbuffered clock net into the parent.

No linters and no side flows. Everybody runs the real flow, so a check that is not in it is never run, however good it is: bazel-orfs's own lint flow (mock OpenROAD, `variant = "lint"`) was adopted by none of ORFS's 173 designs and was removed. The only move is to make a guaranteed hard failure happen earlier, keeping one source of truth: the early check uses the definition the later failure comes from rather than a copy of it. Today such checks run at analysis (`orfs_flow` refuses an unknown ORFS variable) and at the top of ORFS's `floorplan.tcl` (`check_setup`, and mutually exclusive floorplan methods refused before any work is done).

## 3. Finish the macros before grinding on the parent

Iterate a block to done before building the parent on it. Do not add machinery to spare the parent rebuilds that only happen when blocks are iterated under a finished parent; if such a change is proposed, first list the whole category of block changes it must leave the parent unaffected by, because every such shortcut is risk.

## 4. A design README says what is

A design's README gives the current number and the current problems. History (was, fell from, fixed in) lives in PR bodies, the KPI series and its plot, and the `ideas/` inventory. A fixed problem leaves the README, and a figure drawn for it is re-rendered to match.

## 5. A test in a public PR tests the intended behaviour

Prefer a pass/fail test that states the behaviour over a golden-output comparison: in OpenROAD, `check` and `exit_summary` from `test/helpers.tcl`, registered with `check_passfail = True` (Bazel) and `PASSFAIL_TESTS` (CMake), not a new `.ok`/`.defok`. Show it failing without the change before showing it pass.

What generated logic computes can be tested without a simulator: set the inputs and the storage with `set_case_analysis`, read an output's value with `sta::pin_sim_logic_value` (`sta::get_port_pin` for a top-level port), and OpenSTA's constant propagation through the cells' liberty functions does the rest. The worked example is OpenROAD #11669's `src/ram/test/regfile_checks.tcl`: every read of every word, which word a write loads, which clock gate opens, both reset polarities and write priority, each with a negative control that fails (a corrupted word, `write_priority or`). `tee -variable` runs its script unsubstituted, so inside a proc build the command with `list` first.

## 6. A PR that depends on an unmerged upstream PR is a draft

An ORFS change that needs an OpenROAD change not yet in ORFS: test it locally against that OpenROAD, as an A/B with and without it, open it as a draft whose first line names the dependency, and mark it ready only when that PR is merged and ORFS's OpenROAD is bumped past it. Backwards-compatible OpenROAD code kept for the transition is removed afterwards. Every upstream write still needs the human's order.

## 7. Choices in the flow script, facts in the database

A command's choice (accept congestion, say) is passed explicitly on every call that decides; facts (the route, its congestion markers) live in the `.odb`; no command reads a policy some earlier command left in a global. OpenROAD #11525 and ORFS #4563 are the worked example: `repair_antennas` and the incremental reroutes each overwrote `global_route -allow_congestion`, and a congested route stopped counting as a route.

## 8. Relative paths

Commands and docs use paths relative to the working directory, never `$PWD/...` or `/home/...`. A tool that `bazel run` starts from its runfiles tree resolves a relative path against `BUILD_WORKING_DIRECTORY`, as `--dir` on `@bazel-orfs//:dirty` and `ODB_DEBUG_DIR` on an odb-debug target do; a new one does the same.

## 9. Unattended means continue

In an unattended campaign a task that fails or is blocked is written up, and the campaign goes on to the next task; nothing halts the run to ask. Obstacles like a patch conflict are fixed, not reported; only what could not be fixed is. Every question that needs the human belongs before the launch (`/no-paint-drying`), and a gate chooses the next task rather than ending the campaign.

## 10. Chesterton's fence: check what our flow skipped before blaming a tool

Before calling something a tool bug, assume its authors considered it and look for the step our flow skipped that the tool's normal flow relies on. The worked example: Frontend's placed checkpoint had 37,665 pins violating slew by up to 58x, which looked like `repair_design` failing on its own fanout buffers. A second `repair_design` on the same checkpoint cleared every one and took the block from 14.1 ns to 6.2 ns. ORFS runs that second pass in its global-route stage; our blocks are abstracted at `cts`, before it, so they never got it. The fix is ours (where the flow abstracts), not OpenROAD's.

The same fence stands in front of every comparison run under a turnaround setting, and a win at one stage does not predict the next. The second worked example: rebuilding ABC's buffer chains as balanced trees took Frontend's `reg2reg` endpoints over 1,000 ps at synthesis from 16,382 to 566, and at place the gain looked real (5,118 to 3,139 ps). The XiangShan flows had switched timing- and routability-driven placement off for turnaround. With ORFS's defaults back, the flow's own netlist, ABC's chains and all, placed at 2,266 ps with the fewest endpoints over 1,000 ps of any arm, and the synthesis-stage change was worth nothing (#1125, #1128). A turnaround setting is a measurement decision: list what it switches off before trusting a comparison made under it, and measure at the stage that decides.

## 11. Watch a run that grinds past its expected time

Give a long run an expected duration before launch. At one and a half to twice that, look at it rather than wait: what is it doing (a `perf` sample, the stage's own progress), does the question need it to finish, or is the answer already in hand? If the remaining work is not what the question measures, kill it and take the measurement the cheap way, often an odb-debug session on the checkpoint that already exists. The worked example: Frontend's grt stage ground through `repair_timing` (setup and hold) for a comparison that needed only the state after `repair_design`, which one session on the `cts` checkpoint gave in 25 minutes (`ideas/xiangshan-timing.md`, entry 25).

## 12. Test script changes for the parent in a dirty lane; the full build is the dress rehearsal

Every OpenROAD stage action takes all of ORFS's `flow/scripts/*.tcl` as one input (the `makefile` filegroup `orfs_source.bzl` generates), so a carried ORFS patch that edits any script re-keys every block's floorplan, place and CTS. On XSTile that is hours of block rebuilds before the parent stage the change is for even starts, and again for every revision of the change.

While a script change for the parent is being tested, keep its patch out of `ORFS_PATCHES`, `@bazel-orfs//:dirty start` the parent's stage on the cached blocks, copy the edited script into the lane's tree and iterate there (`dirty-lane`); a single substep (`do-2_2_floorplan_macro` on the lane's `2_1_floorplan.odb`) turns around in minutes. Write down each hand edit, and give each number from the lane the lane's caveat. When the change has settled, put the patch in the series and run the full Bazel build once: the final, full dress rehearsal, a belt-and-braces check that the result stands from a clean commit. It is not where the change gets tested.

The worked example: dissolving hardened blocks into XSTile after macro placement. The first parent floorplan with the new ORFS patch spent 5.8 hours rebuilding all five blocks, then failed in its first minute on a check the patch itself added; a fix to one loop in `regfile_dissolve.tcl` would have re-keyed the blocks again.

## 13. Trust the Bazel cache

Never clean the Bazel cache, partly or wholly; a surprising rebuild is investigated through its keys (`cache-miss`). An artifact that must be rebuilt is re-keyed by poisoning the cache: a code change that reaches the building action's key. A comment may be canonicalized away before it reaches it, so check that the target now misses.

## 14. Moratorium on early ranking: alternatives are ranked at grt

Ranking alternatives before global route, by a synthesis, floorplan or
placement number or by an estimate model, is the hill every flow project
dies on: you only know at grt. Do not propose it, or one more experiment
to calibrate it, unless you can name its Chesterton's fence (rule 10),
why the earlier attempts failed, and say what is genuinely new this
time. "A better estimate" is not new. Otherwise spend the machine on
fewer, better global-route arms, chosen from global-route data (the worst
paths, the boundaries they cross, the floor report).

The worked examples, each pointing a different way: rule 10's ABC buffer
trees looked real at synthesis and at place and were worth nothing at
grt (#1125, #1128). A search over keep lists ranked keeping riscv32i's
comparator first at floorplan; through grt it was no better than flat.
XiangShan's keep A/B timed at synthesis pointed one way unbuffered and
the other way buffered, and only grt said which. What earlier stages
miss is the flow's own work: buffering, repair, wire, clock skew, the
blocks' post-layout abstracts.

## 15. A green exit status is not a result

The most expensive diagnoses are of failures that say nothing: the build is green, the run finished, and the output is wrong, missing or stale. There is no error to chase, so check these before inventing a theory:

- **A file that never made it into the commit.** `.gitignore`'s `bazel-*` matches at any depth, so a new `bazel-something/` directory or file is silently left out of `git add`. After adding files, `git status --short` must list them; `git check-ignore -v <path>` names the rule that swallowed one.
- **An edit to content that no longer exists.** A formatter (`fix_lint`) rewrites a file between an edit and the commit, and an exact-text edit made after it "succeeds" on the old text in the editor's memory. Check the committed file, not the edit tool's report.
- **A guard that skips instead of failing.** A flow script that tests `[file exists ...]` and moves on (ORFS's `open.tcl` sources the platform's `derate.tcl` only if it is there) runs without the input and says nothing. When a stage behaves as if an input were not there, prove the file is present in the action's sandbox or the deployed tree, not just in the checkout.
- **A guard that matches the wrong thing.** A grep for "source" in a log matched a line about "resource sharing". When a check passes suspiciously, print what it matched.
- **Output from an earlier run.** `bazel-bin` keeps every output any earlier invocation left, and a stale one looks the same as a fresh one. Read results only from the targets the current invocation built.
- **A monitor that never fires.** `pgrep -f` with a pattern that also appears in the monitor's own command line always finds a match, so "wait until it is gone" waits forever. Before trusting a detector overnight, try it against a running and a finished run.
- **An edited tree under a running build.** Bazel reads sources from the checkout while actions run, and a checkout, stash or edit there fails actions hours in. Keep other work in a separate `git worktree` while a long build runs.
- **An answer about another tree.** A daemon, report server or deployed tree answers about the tree it was started from (`odb-debug`'s `status`). Check the commit or file time it reports against the one being asked about.
- **Fabricated output.** A step that writes an output it did not produce: a `touch`ed result, `{}` for a metrics file, a period of 0 for a design without a clock, a fallback netlist from a mock. The next step reads it as real. When an output looks plausible but small or round, find what wrote it.
- **A test that never runs.** A `skipUnless` on a path that does not exist under Bazel, a `pytest.main()` whose status is thrown away, a test file nothing lists. Green says nothing about it. A new test is seen to fail once, against the bug it guards, before it is trusted.
- **A comparison of nothing.** Two missing files compare equal; a check over an empty list passes. A comparison or a gate counts what it compared and fails when that is zero.

When an investigation finds a silent guard or a swallowed error, make it loud in the same pull request as the diagnosis: turn the skip into an error, pass the exit status on, add the missing log line. A silent failure that is diagnosed and left silent will be paid for again.

## Scale builds to memory, at home

A design with several hardened macros is built with `orfs_schedule()`
(`bazelisk run //<pkg>:build`): macros in waves that fit the memory there
is, the parent alone and last, the record (`resources.json`) kept under
version control and refreshed from measurement. The first record is an
AI assessment in minutes (`scale-to-memory` skill). Two OOM-killed
XSTile builds taught this.
