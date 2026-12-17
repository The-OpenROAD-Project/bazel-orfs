# Upstream's lint and checks, in detail

The detail behind `upstream-pr` §3: the linters each upstream wires up,
and the checks that are not linters but fail a push or a pull request just
the same. Read the configuration named here at the source each time; the
versions and lists change.

## Linters

OpenROAD wires its linters into Bazel at CI's pins (`docs/contrib/LintTargets.md`, `AGENTS.md`); use those and nothing else:

- `bazelisk run //:fix_lint` does everything: formats, then lints, C++, Tcl, Starlark, Python and YAML. `bazelisk test //:lint_test` checks without writing.
- One language at a time: `//:tidy_cc` (clang-format, not clang-tidy), `//:tidy_tcl`, `//:tidy_bzl`, `//:tidy_py` and `//:tidy_yaml` format in place; `//:fmt_<lang>_test` and `//:lint_<lang>_test` check. The full list is `docs/contrib/LintTargets.md`.
- clang-tidy is not in `fix_lint`. It runs as a Bazel aspect with the LLVM toolchain's clang-tidy, as CI's Clang-Tidy-Bazel job does: `bazelisk build --config=lint //openroad/<module>/...` for each module the change touches, then `tools/lint/collect_clang_tidy.sh "$(bazelisk info bazel-bin)" tidy.txt` for the findings; the build alone prints none. CI fails only on findings on lines the pull request changes. Fix those and leave the rest: a module has hundreds of findings on lines nobody touched.
- Under remote execution the clang-tidy actions can fail with `'stddef.h' file not found`, and the collector then counts only the files that ran. Add `--strategy=AspectRulesLintClangTidy=local`, and read the collector's `clang-tidy outputs` count before trusting `Findings: 0`.
- Lint the branch merged with upstream's master, in a local throwaway merge that is never pushed. CI lints that merge, and the lint configuration changes on master too: a branch based before OpenROAD's bfa8233b0c cannot run clang-tidy at all on its own.

Where upstream has not wired a linter into Bazel (ORFS), read the version from upstream's CI configuration (`.github/workflows/black.yaml`; tclint and tclfmt in `.github/requirements/requirements_lock.txt`) and install exactly that version in a venv under `tmp/`. Do not copy the versions into this skill; they go stale.

Generated files equal their generator's output. ORFS's variable documentation is generated from `variables.yaml`; run the generator, and when it also rewrites drift unrelated to the change, put only the change's part in by hand so the diff stays the change's.

Lint every commit, not only the last: a series where commit 2 fixes commit 1's lint is two concerns, one of them noise.

A patch for ORFS reads its variables plainly, as ORFS's `docs/contrib/TclContract.md` asks: a default in `variables.yaml` and `$::env(NAME)`, no `env_var_*` or `info exists ::env(...)` guard.

## OpenSTA

- OpenSTA is styled by hand: no `clang-format`, no formatter at all. Match
  the surrounding code line by line.
- Its Bazel build runs only inside an OpenROAD tree (`openroad/sta`): build
  and test an OpenSTA change there, in an OpenROAD checkout whose submodule
  points at the branch.
- Some of its gtests (the search tests among them) are wired only into
  OpenSTA's own CMake build: a local `bazelisk test //openroad/sta/...`
  does not compile them, and CI will. When a change touches a public
  signature, grep every gtest for its callers and fix them before the push.

## Security-Scan

OpenROAD's repositories run a Security-Scan check that refuses certain
words in files and commit messages. Before each push, read the word list
at its public source (`git/hooks/pre-commit.py` in
The-OpenROAD-Project/security) and check the diff and the messages against
it. Do not copy the list here; it changes.

## CLA-gated repositories

A repository behind a contributor licence agreement bot (the Bazel Central
Registry) fails on a `Co-Authored-By` trailer for an account that has not
signed it. Leave that trailer out of commits there.
