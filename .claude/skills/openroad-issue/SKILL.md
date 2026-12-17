---
name: openroad-issue
description: >-
  Writes a copy-paste-ready GitHub issue for an OpenROAD bug: a `git am` patch that adds a
  failing bazel test on origin/master, whittled to text files that reproduce in seconds, with
  the root cause in plain prose. Use when an OpenROAD bug is understood well enough to report,
  or when asked to draft an upstream OpenROAD issue.
---

> **Repo**: Spans two repos. Bazel builds of the flow and the issue file happen in the bazel-orfs root. Source reading, `git format-patch` and `git am` happen in an OpenROAD clone in `tmp/OpenROAD` (`git clone --recurse-submodules https://github.com/The-OpenROAD-Project/OpenROAD tmp/OpenROAD`).

The measure of an issue is how fast a developer goes from "I see this in
my queue" to "I have it reproducing under a debugger": check out
origin/master, apply the patch, `bazelisk test`, observe the failure.
Every step here compresses the reproduction from gigabytes and hours to
kilobytes and seconds. Do not bury that under analysis.

## Output

A standalone `.md` file in `tmp/`, small enough to paste into a GitHub
issue body (limit about 65,536 characters), for the human to review and
post. Never push or post it yourself.

It reads top-down as an action sequence: apply this patch to
origin/master, run this test, observe the failure. Root cause and context
come after, in plain prose. OpenROAD's issue templates and forms decide
the headings and the title; read them at the source and fit the action
sequence into them (`upstream-templates`).

The reproduction is a `git format-patch` that adds a failing bazel test
to the OpenROAD tree. When it cannot fit in a bazel test (more than about
500 lines of test data, an external PDK, a multi-step flow), attach a
`.tar.gz` with a run-me script instead (`untar-and-run-report`).

### Formatting rules

Write like a note to a colleague, not a generated report.

- No markdown headers, bold, italics, Mermaid or `<details>` in the issue
  body; blank lines separate sections. Tables only for large, genuinely
  tabular data. Do not hide the patch.
- Bare 40-character commit hashes, not in backticks: GitHub links them.
- Permalinks for source references
  (`https://github.com/The-OpenROAD-Project/OpenROAD/blob/<sha>/path#L42`).
- Indented code blocks (4 spaces) for short commands; fenced blocks only
  for the patch.
- No hard line wrapping in prose.

### Issue template

````
[<module>] <symptom in plain language>

Tested on origin/master <40-char-sha>.

Apply the patch at the bottom and run:

    bazelisk test //openroad/<module>/test:<test_name> --test_timeout=30

<what you'll observe: crash / hang / timeout / wrong output.>

    [ERROR XXX-NNNN] <exact error text, 1-3 lines>

<1-3 sentences of root cause in plain prose, source referenced by permalink.>

<optional: additional context in plain prose.>

---

Reproducer (git am on origin/master <sha>):

```
<git format-patch for commit 1 — adds the failing test>
```

<if you have a clean fix, include it:>

Fix (git am on origin/master <sha>):

```
<git format-patch for commit 2 — fixes the bug>
```

<if not, replace the Fix section with prose:>

We tried <approach 1> and it broke <X tests> because <reason>.
We tried <approach 2> and it broke <Y tests> because <reason>.
The question that unblocks a fix: <specific question for the maintainer>.
````

Title: `[module] symptom in plain language`, OpenROAD's convention.

## Workflow

### 1. Understand the bug

Search `tmp/OpenROAD/openroad/` for the error string: which code path
produces it, under what conditions, and what the intended behaviour is.

When the error is a verdict without a reason (DRT-0073 and the like), get
the tool's own reason before reading code: the odb-debug daemon's
`pin_access` tool returns DRT's markers per rejected candidate, and its
`image` tool draws the area headless for the issue (`odb-debug` §3). A
maintainer reads the constraint DRT names faster than any theory of ours.

### 2. Create or find a reproduction

If one exists (a `bug.tar.gz`, a failing bazel build), extract it and
verify it reproduces on the latest OpenROAD. If not, deploy the failing
stage into a dirty-lane tree and run the failing substep there
(`dirty-lane`):

```bash
bazelisk run //:dirty -- start //<package>:<module> <stage>
tmp/<package>/<module>/make do-<substep>
```

Within a stage, substeps share a mutable ODB in the tree: each reads the
ODB the previous one left, so to run substep N, run substeps 1 to N-1
first (`make do-2_1_floorplan` before `make do-2_2_floorplan_macro`).
With `substeps = True` on the `orfs_flow`, the cache holds each
substep's `.odb`, and a tree can start inside the stage.

From there, write a `bug.tcl` that loads the failing stage's `.odb` and
runs the failing command, and note which earlier step created the bad
state. For a self-contained archive instead, `make <script>_issue` in the
tree (`untar-and-run-report`).

### 3. Reproduce on origin/master

```bash
cd tmp/OpenROAD
git fetch origin && git checkout origin/master
git submodule update --init --recursive
bazelisk build //:openroad      # binary at bazel-bin/openroad
git rev-parse HEAD              # the 40-char SHA the issue quotes
```

Verify the bug reproduces at this exact commit before going on.

When it does not, upstream has probably fixed it since the pin, and the
deliverable changes: a `//:bump` onto that fix, not an issue the
maintainer already closed, and not a flow knob that would outlive its
reason. Find the change in the subsystem the error names (DPL to
`openroad/dpl`, RSZ to `openroad/rsz`, GRT to `openroad/grt`, STA to
`openroad/sta`, ...), from the pinned commit in `MODULE.bazel`'s
`@openroad` `archive_override`:

```bash
git -C tmp/OpenROAD log --oneline <pinned-sha>..origin/master -- openroad/<tool>
```

Look for a default that flipped, an engine that was replaced, a fatal
error that became a warning, or the message text itself reworked. Run the
failing step on upstream's binary to confirm (`byo-openroad`: a newer
binary reads the pinned flow's ODB). Do the same check before reaching
for a flow-knob workaround, not only before filing.

### 4. Shrink it to text files

Whittle the `.odb`, convert it to DEF, cut the LEF and liberty down to
what the failing command parses, and rebuild `bug.tcl` on the text files:
[reference-whittle.md](reference-whittle.md) has the `whittle.py`
invocation, its traps and the minimisation steps. Read it before the
first whittle run. The goal is the smallest case that reproduces the
idiomatic problem, each file tens of lines, the test failing in under 30
seconds.

### 5. Package the reproducer as a patch

In the OpenROAD clone at origin/master, under
`openroad/<module>/test/`:

- the minimal LEF, DEF and liberty files and a test Tcl script;
- a pass/fail test that states the intended behaviour: `check` and
  `exit_summary` from `test/helpers.tcl`, listed in the module's
  `PASSFAIL_TESTS` in `openroad/<module>/test/BUILD`, rather than a new
  `.ok` file (`dogfooding`, rule 5). A `.ok` file only where
  the module's tests are golden-output by nature;
- a test entry in `openroad/<module>/test/BUILD`.

Verify with `bazelisk test //openroad/<module>/test:<test_name>
--test_output=streamed`, commit, then `git format-patch origin/master`.
A reproducer-only issue is valuable; do not block on a fix. Never dig
through the bazel cache or sandbox for test logs: `--test_output=streamed`
for one test, `--test_output=all` for a batch.

What the exploration found goes where the next person looks: a code
comment for a fix's non-obvious reason, the issue's root-cause prose for
architectural context, the commit message for the facts behind the fix
("5 call sites use .value(); 3 others already check the optional"). Not
review comments, plan files or chat, which nobody searches.

### 6. Add a fix (optional)

1. Before finalising a fix, write a second test that passes on clean
   master and exercises the same code path. It constrains the fix: if the
   fix breaks it, the fix is too broad.
2. Fix the bug as a second commit, update a `.ok` file the test's output
   changes, and run the module's existing tests for regressions.
3. `git format-patch origin/master` gives one file per commit; each goes
   in its own fenced block in the issue.

If the fix is not clean (it breaks other tests), leave it out and say in
prose what was tried, what broke and the specific question that unblocks
a fix. A reproducer with a clear question gets a faster answer than a
reproducer alone.

A C++ unit test proves a fix at the API level and compiles in seconds
when its build graph is right: `odb-to-cpp` turns the whittled `.odb`
into one, and [reference-fix-time.md](reference-fix-time.md) says how to
shape its `cc_library`, and what else shortens the time to a fix. Read it
when a fix is included or the issue needs a maintainer's attention.

### 7. Write the issue

Follow the template. The origin/master hash, the patch command, the test
command and the observed failure come first; the root cause follows in
plain prose with permalinks built from the SHA; the patch goes at the
bottom, being the longest part. For context, `git -C tmp/OpenROAD log
--oneline -- <src-dir>` shows recent activity in the area; search for
related open issues and pull requests.

### 8. Purge and hand off

Run the Confidentiality purge (`CLAUDE.md`) over the issue and the patch:
no local paths, private repository URLs, credentials, private email
addresses, internal project names, or references to anything but public
issues. Save the issue as `tmp/issues/<slug>.md` and hand it to the
human, who decides when and how to post.

### 9. Carry the fix here

A bug patched locally and never reported is debt that compounds; report
it. Until upstream has the fix, carry it in bazel-orfs as a patch on the
`@openroad` override, its header saying what it fixes and how it retires
(`docs/agent-rules.md`, "Upstream repositories are read-only";
`carried-patches`).

## Checklist

- [ ] Tested against the latest origin/master (bare SHA in the issue body)
- [ ] Patch applies cleanly with `git am`
- [ ] The `bazelisk test` command reproduces the failure
- [ ] Reproduces with `-threads 1` (deterministic)
- [ ] No absolute paths or environment variable dependencies in the patch or test files
- [ ] All files are text (no binary `.odb`)
- [ ] Test runs and fails in under 30 seconds
- [ ] Issue body under about 65,536 characters
- [ ] No markdown headers, bold or collapsible sections in the issue body; tables only for large, genuinely tabular data
