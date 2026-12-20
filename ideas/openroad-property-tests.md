# OpenROAD pdn/drt tests: properties and run-to-run comparisons, not goldens; Lean is not the lever

Status: **studied, not built (2026-12-20).** Lean was looked at as a way
to replace OpenROAD's golden-file tests for `pdn` and `drt`. It is not a
good match: most of the saving needs no Lean at all. Nothing is filed
upstream; any OpenROAD change waits on an order.

## Problem

`pdn` and `drt` regression tests write a DEF and a log and diff both
against stored goldens (`.defok`, `.ok`). Nothing asserts a property
such as "every power pin connected", "no shorts" or "routing matches the
netlist", so a correct change and a regression look the same, and every
legitimate behaviour change means regoldening. Measured on OpenROAD at
the commit ORFS pinned on 2026-12-13 (non-merge commits, all history,
path heuristic):

| | Tests | `.defok` | Commits touching goldens | Goldens only | Forced by another module's change | Last 12 months |
|---|---|---|---|---|---|---|
| pdn | 202 Tcl + 553 gtest | 153 (64 MB) | 238 | 48 | 11 | 62 |
| drt | 25 Tcl + 118 gtest | 16 | 120 | 35 | 6 | 31 |

Typical goldens-only commits are "pdn: fix defoks" and "update ok
files". Log goldens couple modules: an `ifp` log change forced `pdn`
test edits. Merge conflicts on goldens could not be counted from
history.

## Idea

Swap goldens for checks that stay true when geometry legitimately moves,
in C++ inside OpenROAD's existing tests, cheapest first:

1. **Run-to-run comparisons, no specification needed.** Compare two
   runs within one test instead of a run against a stored golden. For
   drt:
   - distributed against local (`*_distributed`, `server1/2`);
   - a replayed dumped worker against the original (`*_dump_worker`,
     `test_worker`);
   - two identical runs, byte for byte;
   - routing an already clean design again changes nothing;
   - after an incremental change, untouched nets keep their routes and
     changed nets are connected (`ispd18_sample_incr`, `*_reroute*`).

   Thread count 1 against N only if drt promises that; not checked.
2. **Things a tool must not touch.** drt leaves the netlist unchanged,
   and pre-routed and special wiring stays byte-identical
   (`*_preroute`).
3. **Hard correctness of every output.** Connectivity (union-find over
   overlapping shapes and vias, LVS-lite), no shorts, pin access
   (inside the pin shape, enclosure met), well-formed geometry,
   non-default rules met. For pdn, every power/ground pin reaches its
   grid; `psm`'s `check_power_grid` already does that, and the pdn
   tests do not call it.
4. **An independent rule check that agrees with drt's own**
   (`check_drc`, `gcTest`) on a subset of rules: shorts, parallel-run
   spacing, end-of-line, cut spacing, minimum area, minimum step. A
   mismatch means one of the two checkers has a bug.
5. **What is not a property:** wirelength, vias, violations left after
   iteration N and runtime become metrics with tolerances; error-path
   tests assert message IDs; a few small geometry goldens stay as
   sentinels where the exact shape is the point (`via_access_layer`,
   `eol_two_sides`).

Groups 1 and 2 remove goldens from about half of drt's regression tests
with no checker and no new toolchain.

### Why not Lean

Proving OpenROAD's C++ correct is out of reach: seL4 took about 12
person-years for roughly 10,000 lines of C, and pdn plus drt are about
85,000 lines of multithreaded C++ whose heuristics have no
specification. The realistic Lean pattern is a checker proved against a
specification and run on the tool's output, as SAT proof checkers are
(Lean's `bv_decide` LRAT checker, cake_lpr). It would not replace the
properties above, only make the checker in group 3 provably right and
give the design rules in group 4 an exact definition.

- **Where Lean would win:** a checker that cannot share the tool's bugs
  (a C++ checker tends to reuse OpenROAD's geometry and rule code); LEF58
  rules written as definitions instead of prose; proofs over all inputs
  for small cores (via enclosure, strap and via placement); an
  executable reference model for differential testing, as AWS Cedar did
  (4 bugs found by proofs, 21 by differential and property-based
  testing). PDN fits that best: its output is close to a function of its
  configuration. drt's quality has nothing to specify.
- **Where it loses today:** reading multi-megabyte DEF/ODB, the C++
  boundary, and CI. No verified design-rule, LVS or routing checker
  exists in the literature found, so it would be research, not a saving.

**When this is revisited,** the Bazel Central Registry will very likely
carry Lean rules or a Lean toolchain module, which removes the CI
objection (in December 2026 there were no mature Bazel rules for Lean).
The other objections stand: the specification work, and that C++
property tests get most of the savings first. A Lean PDN connectivity
checker (JSON dump of one supply net and its pins; prove every pin
reaches the grid and no shape touches another supply net) is the
smallest pilot if the trust a proved checker gives is ever wanted.

Sources: Cedar https://arxiv.org/abs/2407.01688 ; cake_lpr
https://link.springer.com/10.1007/s10009-022-00690-y ; certifying
algorithms https://people.mpi-inf.mpg.de/~mehlhorn/ftp/WuhanFAW.pdf ;
verified interval trees and rectangle sweep
https://arxiv.org/abs/1610.06996 ; seL4 effort
https://trustworthy.systems/projects/OLD/l4.verified/numbers ; ISPD-18
routing evaluation https://www.ispd.cc/contests/18/index.html .

## Impact

For OpenROAD maintainers: fewer regolden commits (83 goldens-only commits
in pdn and drt so far, plus golden churn in 193 more that also changed
source), no cross-module test breakage from log changes, and tests that
fail only when something is wrong. Not measured: how many future
"fix defoks" commits a property suite would have avoided; a pilot would
measure that, and check it catches a deliberate mutation (a deleted via).

## Effort

- Groups 1 and 2: small; test-script changes inside OpenROAD.
- Groups 3 and 4: medium; a C++ connectivity, shorts and rule-subset
  checker on the ODB.
- A Lean checker: large, mostly specification; only after the C++ route
  has paid off.

All of it is an OpenROAD change and waits on an order for an upstream
pull request.
