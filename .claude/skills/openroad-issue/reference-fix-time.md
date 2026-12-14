# Shortening the time to a fix

Filing is not the goal; the fix is. Who maintains the module, how fast
they respond and what they are working on is in `gh` and `git log`:

```bash
# Who commits to this module?
git -C tmp/OpenROAD log --format="%an" -50 -- openroad/<module>/src/ | sort | uniq -c | sort -rn
# How fast do they close issues?
gh api "repos/The-OpenROAD-Project/OpenROAD/issues?state=closed&per_page=10" \
  -q '.[] | select(.title | test("\\[<module>\\]")) |
  "\(.assignees | map(.login) | join(",")) \(.created_at[:10]) \(.closed_at[:10])"'
# What are they working on now?
gh pr list --repo The-OpenROAD-Project/OpenROAD --search "<module>" --json number,title,author
```

## Levers

- **An issue with a patch, not a pull request.** It does not clog CI:
  the maintainer integrates it on their terms, alongside their other
  changes, and nobody babysits lint and regression runs.
- **A complete patch over a reproducer alone.** The maintainer reviews
  and merges instead of investigating and fixing.
- **A C++ unit test over a Tcl regression test.** Faster iteration, a
  smaller blast radius, easier review, no LEF, DEF or liberty platform
  dependencies.
- **A fast-compiling test** (below): a maintainer who sees a 5-second
  compile wants the pattern elsewhere.
- **Mention the right people.** Who self-assigns, who responds fast, who
  owns the code; a terse mention ("Patch included with unit test") is
  enough.
- **Align with ongoing work.** When the maintainer has open pull requests
  in the same area, reference them; the fix may be absorbed.

## The build graph of a unit test

A unit test compiles in seconds, not minutes. When a `cc_test` depends on
a monolithic module library (`//openroad/mpl`), extract the code under
test into a focused `cc_library` with minimal deps, typically odb and utl.

Signs a test needs it:

- `features = ["-layering_check"]` in the BUILD: it includes private
  headers and the dependency graph is wrong;
- the deps list has `//openroad/<module>`, the whole module;
- the test takes minutes to compile on a cold cache.

The fix:

1. Extract the class under test into `<Class>.h` and `<Class>.cpp`.
2. Add `cc_library(name = "<class>")` with only the deps it needs.
3. Point the `cc_test` at `//openroad/<module>:<class>`.
4. Qualify message IDs (`utl::MPL`, not bare `MPL`): the test is outside
   the module's namespace-level using declarations.
