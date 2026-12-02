# Claude Code Instructions

## Git

Always use `git commit -s` to include a `Signed-off-by` trailer.

You may push feature branches and open, comment on, and update pull
requests yourself **on this repo** — but **only after running the
Confidentiality purge** (see below) over everything that will leave this
machine.

**Always human-only, on every repo** — never do these yourself:

- `gh pr merge` (or merging via `gh api`) — merging is the human's call.
- `git push` to `main` or any protected branch. Push to a feature branch
  and open a PR instead.
- **Anything that writes to an upstream repository** — ORFS, OpenROAD,
  yosys, the BCR, any repo that is not bazel-orfs: opening a pull request
  or issue, commenting on one, pushing a branch to a fork for one. See
  "Upstream repositories" below. The human decides if and when to
  upstream; you carry the fix here as a patch until then.

If you are on `main` or a detached `HEAD`, create a feature branch before
committing.

Do not use sunset or deprecated GitHub features; when a `gh` command fails
on one (Projects classic breaks `gh pr edit`, for instance), follow
`.claude/skills/github-deprecations/SKILL.md`, which lists the known ones and
the REST or Actions replacement for each.

## Confidentiality purge

Before anything leaves this machine — every PR, PR comment, pushed commit,
issue, or `gh api` write — review the full outbound content and remove or
neutralize:

1. **Local paths & usernames** — absolute local paths (`/home/…`, scratch
   dirs), host/machine names, OS user names. Rewrite to neutral or
   repo-relative form.
2. **Employer & private contacts** — employer or org-internal names,
   private email addresses, and details visible only inside the
   maintainers' organization.
3. **Private URLs & internal references** — private repo/registry URLs,
   internal ticket/issue/PR cross-references, internal branch names,
   CI/dashboard links, and Claude session links (a `Claude-Session:`
   trailer, a `claude.ai/code/session_...` URL; `docs/agent-rules.md`).
4. **Secrets & embargoed material** — any token, key, or credential
   (always), and any unpublished or embargoed technical detail that isn't
   already public.
5. **Derived values** — a hash, digest or other encoding of anything
   above counts as the thing itself when the input is guessable (a
   hostname, a username, a path): it confirms a guess. Drop the value,
   don't hash it. A grep for plain text does not find these; read every
   tool-generated file that will be published.

When in doubt, leave it out. If you can't confidently purge something,
stop and ask the human rather than publishing it.

## Formatting

Before committing, run `bazelisk run //:fix_lint` to format and lint all changed files. This is the single source of truth — do NOT run `buildifier` or `black` individually, as `fix_lint` handles all of them with the correct CI-compatible configuration:

- `buildifier` on changed `.bzl`/`BUILD`/`MODULE.bazel` files (respects `.bazelignore`)
- `black` on changed `.py` files, the version `requirements_dev` pins, run from bazel: nothing to install on the host

Just run:

```sh
bazelisk run //:fix_lint
```

When touching `MODULE.bazel` or a `visibility`, also run
`bazelisk run //:public_surface`. It fails on a non-dev `bazel_dep`
nothing shipped uses, on a shipped file naming a dev-only repo, and on a
public target under `test/`; the docstring in `public_surface.py` is the
policy. CI runs it after lint.

When touching a shell script, a `patch_cmds` entry, or a python file the
host interpreter runs, also run `bazelisk run //:host_tools`. Bazelisk is
the only thing a consumer must install; beyond it, nothing may be needed
that has not been on every supported Linux for a decade. It fails on a
denied tool (`jq`, `yq`, `perl`, `docker`, `cmake`, ...) in a shipped
script or `patch_cmds`, on an undeclared host-`python3` call site, and on
a host-run python file whose syntax floor is above 3.6 (RHEL 8, SLES 15);
the docstring in `host_tools.py` is the policy. CI runs it after
`//:public_surface`.

## Rules every bazel-orfs workspace shares

The rules for synthesis, bumping, the Bazel cache and debugging, with the
skills that carry them, are written once for bazel-orfs and every
workspace that depends on it; consumers get them, and the skills
`tools/agent/agent.py` lists in `EXPORTED_SKILLS`, through
`@bazel-orfs//:agent` (`tools/agent/README.md`):

@docs/agent-rules.md

These skills stay in bazel-orfs, for reporting what the skills above
found:

- `/openroad-issue` — file it upstream as a `git am` patch + failing bazel test.
- `/untar-and-run-report` — ship it as an untar-and-run `.tar.gz` archive.
- `/odb-to-cpp` — turn a whittled `.odb` into a self-contained C++ unit test.
- `/study-pr` — publish a measurement study as a closed bazel-orfs pull request.
- `/idea` — write an idea down in `ideas/`.
- `/upstream-templates` — write an upstream issue or pull request to that repository's own templates and rules, read at the source each time.
- `/web-pr-animation` — show a web viewer change as before/after animations in its pull request.

## Upstream repositories: moratorium on pull requests

Upstream repositories are **read-only for you** unless the human gives an
explicit order for a specific change. That covers every write: opening a
pull request or issue, commenting on one, pushing a branch to a fork in
preparation for one, any `gh api` write. It applies to ORFS, OpenROAD,
OpenSTA, yosys, the BCR and its modules, and every other repository that
is not bazel-orfs. A fix being correct, small, or obviously wanted is not
permission; neither is the fix having been carried here for a while.

When a fix is needed upstream, **carry it here as a patch**: a
`patches/00NN-orfs-*.patch` listed in `ORFS_PATCHES` (`orfs_source.bzl`)
for ORFS, the equivalent override mechanism for other modules. The patch
header says what it fixes, that it is not upstreamed, and how it retires
(the `//:bump` onto an upstream that carries the change). Carrying it
here is what proves the fix is needed and lets it churn where the churn is
cheap; the human prompts the upstream PR when the fix has settled and the
timing is right. Report carried patches as candidates for upstreaming;
do not act on them.

When the human orders one, the `upstream-pr` skill turns the carried
patches into the pull request: one commit per concern, written for the
upstream reader, linted at upstream's versions, a draft that is
force-pushed only until it is ready for review, every review-bot
comment verified, answered and resolved, and the carried patch left as
it is while the pull request settles, unless something here is urgently
broken.

Within this repo, the Git policy above and the Confidentiality purge
still govern every push and PR. Use `gh api` writes here only for an
action that is already allowed, post-purge — never for merges, branch
protection, or repo administration.

## AI Guardrails

To prevent accidental destruction of the Bazel cache and state corruption,
both Claude Code and antigravity run the shared PreToolUse guard in
`.claude/hooks/guard_tool.py` — the single source of truth for these hard
stops. Antigravity reaches the same file through
`.agents/scripts/guard_tool.py`, so a rule can never be live for one agent
and missing for the other.

- `bazelisk clean` and `bazel clean` are blocked.
- Building with CMake (`cmake`, `ccmake`, OpenROAD's `etc/Build.sh`) is blocked; bazel is the only build path.
- Running yosys's `equiv_*` passes is blocked, in a command line or a script yosys is given; it is too slow. Check equivalence with kepler-formal LEC (`test/lec`, the `surgery` skill).
- Running or building the OpenROAD Qt GUI (`openroad-qt`, `openroad -gui`, `make qt_<stage>`, `@openroad//:openroad-qt`) is blocked; the agent cannot see it, and bazel-orfs's OpenROAD has no Qt. Use the odb-debug MCP server, and extend `tools/odb_debug` when no tool there answers the question. The web viewer's `make gui_<stage>` stays allowed.
- Running odb-debug's client or MCP server from a shell (`python3 tools/odb_debug/odbdebug.py`, `tools/odb_debug/mcp_server.py`, or `bazel run` of either) is blocked; ask through the odb-debug MCP tools, whose replies are capped. Starting the daemon (`bazelisk run <stage>_odb_debug`) stays allowed, from any worktree: an absolute `ODB_DEBUG_DIR` naming the session's `tmp/odb-debug` reaches the session's MCP server.
- Git operations (`checkout`, `switch`, `rebase`, `cherry-pick`, `merge`, `reset`, `pull`) on local `master` or `main` branches are blocked. Use remote-tracking branches or detached HEADs instead.
- `git push` to `master` or `main` is blocked; push a feature branch and open a pull request instead.
- Deleting, moving or force-updating a local `master`/`main` (`git branch -f/-D`, `git update-ref`, `git worktree add`) is blocked.
- Creating a git worktree outside the checkout's own `./tmp/` (`git worktree add <path>`) is blocked; put it under `tmp/`.
- Merging pull requests (`gh pr merge`, or a merge or branch-protection write through `gh api`) is blocked; merging is the human's call.
- Spelunking in `bazel-*` output directories and `.cache` using native tools (`grep`, `find`, `cat`) or agent file-reading tools is blocked to prevent context explosion. Narrowly exempted: reading an existing regular file of at most 64 KiB by its exact path, so a small generated artifact whose name is known after a build stays readable; a directory, a glob, a path that is not built yet and a big log all stay blocked.
- The use of the global `/tmp` directory is blocked. Always use a local `./tmp` directory for scratch work. Narrowly exempted: an existing regular file of at most 64 KiB inside the agent's own `/tmp/claude-<uid>/` tree, so the hardcoded paths of bundled skill assets and session files stay reachable; the rest of `/tmp` stays blocked.

The list above is asserted equal to `guard_tool.py --explain` by
`//:guard_tool_test`, so it cannot drift from what is actually enforced.
