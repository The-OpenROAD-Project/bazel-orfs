---
name: review
description: >-
  Reviews the changes since main in bazel-orfs for style, policy and consistency: lint, a local
  replica of CI's fast checks, Bazel conventions, swallowed errors, the cruft test (does
  everybody benefit, or does everybody pay?), security and documentation, then numbered findings
  and an offer to fix them one clean commit each. Use when asked to review a branch or before
  opening a pull request.
---

Review the changes since main for style, policy and consistency in bazel-orfs.

ARGUMENTS: $ARGUMENTS

## 1. Gather context

`git fetch origin` and check that `origin/main` is an ancestor of HEAD; if not, warn that a rebase is needed before merging. Read the uncommitted changes, the commits since main, the changed files and `CLAUDE.md`.

## 2. Lint

`bazelisk run //:fix_lint`. Report the formatting changes it made and fix any lint warnings.

## 3. Local validation

CI's fast checks, run here in seconds instead of a CI round trip. Fix a failure before going on to the style review.

```sh
# Analysis of every target, no actions (`analyze-before-push`): conflicting
# actions (two `orfs_flow` targets with one name and variant), missing deps,
# label errors, a broken `select()`.
bazelisk build //... --nobuild

# The mock openroad/klayout override paths and the bump logic, cheaply.
bazelisk test //test/bump:bump_test --test_output=errors
bazelisk build //test:lb_32x128_mock_openroad_floorplan

# New files .gitignore swallows: `bazel-*` matches any name starting with
# "bazel-" (a fixture file). Rename it or `git add -f`.
git check-ignore $(git ls-files --others --exclude-standard)
```

## 4. Bazel conventions

For changed Bazel files: correct rule types and attributes, no deprecated patterns; the narrowest visibility that works; target names that follow the existing ones; no unnecessary or circular dependencies; canonical labels, no hardcoded paths.

## 5. Consistency

Do changed files follow the patterns of their neighbours, and sit where such files sit? Is anything duplicated that should be shared? Do new rules and macros follow the project's provider pattern (`OrfsInfo`, `PdkInfo`, ...)?

## 6. Hacks and workarounds

- Hardcoded paths or local-only workarounds.
- Commented-out code, or a TODO without explanation.
- Temporary workarounds that are not documented as such.
- Files that look generated but were hand-edited.
- Swallowed errors (`docs/agent-rules.md`, "No swallowed errors"): grep the added lines for
  `|| true`, `catch {`, `except` with `pass` or `continue`, `skipUnless`, `2>/dev/null`,
  `env_var_equals`, `env_var_exists_and_non_empty`, `env_var_or_empty`, `info exists ::env(`,
  `touch `, `echo '{}'` and a default standing in for a measured value. Each one says, in the
  code, why it is not an error, or it is a finding.

## 6b. The cruft test: does everybody benefit, or does everybody pay?

Cruft is **whatever is a net negative summed across all users** — carried,
read, reviewed, maintained and kept working at every bump by people who never
wanted it, to save one person from recreating it.

bazel-orfs is shared and public, so weigh every permanent addition — file,
macro, flag, target, skill — against that sum, and note which way the economics
now point:

**Throwaway is cheaper than it used to be; generic is not.** AI has collapsed
the cost of writing a hack that is used once and deleted, while the cost of a
generic feature is mostly *after* it is written — review, documentation,
maintenance, the behaviour it locks in, the bump that breaks it. So the
category of things better done ad-hoc and thrown away is **growing**, and the
threshold a change must clear to earn permanence has risen with it. The default
is throwaway; permanence is what needs justifying.

The question to ask is therefore not "is this useful?" but:

- **Would recreating this ad-hoc next time be cheaper than everyone carrying
  it?** If yes, throw it away. Being genuinely useful once is not an argument
  for keeping it.
- **Would a stranger who never heard of the task that motivated it benefit?**
  If it only makes sense for one experiment, one design, one vendor PR or one
  debugging session, it is cruft here however good it is.
- **Is it named after an occasion rather than a capability?** A macro, skill or
  target named for a specific study, PR number or investigation is a strong
  signal its lifetime should have been that occasion.
- **Is there an existing home?** A lesson usually belongs appended to the skill
  or doc where someone will trip over it, not in a new document. New surface is
  the fallback, not the reflex.
- **Does it have a retirement path?** Occasion-specific things belong in a
  carried patch with a `retire at the //:bump onto ...` header, or in a
  reference PR that is opened and closed — not merged into the shared tree.

When a change mixes both, split it: land the part everyone benefits from as its
own single-concern PR, and keep the occasion-specific part out of the tree.

## 7. Security

State the risk (high, medium, low) of each finding and whether it is intentional or needs a fix:

- **Unqualified PATH execution**: a script or rule that runs a binary from `PATH` without pinning (`exec klayout "$@"`); check that the risk is documented.
- **Command injection**: unquoted `$VAR` in command position, `eval`, or backticks with user-controlled input.
- **Credential exposure**: a new file that holds or references secrets, tokens, keys or `.env` files; `.gitignore` excludes them.
- **Unsafe downloads**: `http_archive` or `http_file` without `sha256`; a new `urls` entry has a pinned hash.
- **Sandbox escapes**: a `genrule` or `run_shell` action that writes outside `$@` or uses `$BUILD_WORKSPACE_DIRECTORY` (expected in a `bazel run` script, not in an action).
- **Overly broad visibility**: `//visibility:public` on a target that should be narrower.

## 8. Documentation

For changed `.md` files: code examples are syntactically correct, internal links point to files that exist, the tone is welcoming and matter-of-fact.

## 9. Findings

A numbered list of concrete suggestions, grouped by file. Each says what is wrong or inconsistent, what the existing code or docs do, and the specific fix (exact text, or the command to run). Policy violations before build breakage, missing content and style nits; within that, least churn first. End with a verdict: "Ready to merge", "Needs minor fixes" or "Needs significant work".

## 10. Offer to fix, and to clean up commits

Show a numbered menu of the fixes and the commit cleanup, and wait for the user to pick by number before acting:

```
Actions available:
  [1] Fix: <description of issue 1>
  [2] Fix: <description of issue 2>
  ...
  [N] Restructure commits: split/squash into one-commit-per-concern
  [A] Apply all fixes
  [S] Skip
```

Apply the picked fixes one at a time, a clean commit each. Offer the restructuring when a commit since main mixes unrelated concerns (a formatting fix with a feature, a refactor with a bug fix): each commit is one logical change, self-contained and reviewable alone, with a clear message, made with `git commit -s`.
