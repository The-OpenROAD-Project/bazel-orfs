---
name: upstream-pr
description: >-
  Turns fixes carried in bazel-orfs as patches into an upstream pull request (OpenROAD, ORFS, ...)
  a maintainer can review: one commit per concern, written for the upstream reader, linted with
  upstream's own Bazel-wired tools, a draft reviewed with the bot's `/review` where available and
  force-pushed only until it leaves draft by itself, merge commits after, bot comments answered,
  the carried patch left alone while it settles. Use only once the human has ordered the upstream
  pull request, before every push to one, and when its lint or clang-tidy check fails.
---

> **Repo**: Run from the bazel-orfs root, with a clone of the upstream repository (OpenROAD, ORFS, ...) in `tmp/`. Applies only once the human has ordered the upstream pull request; until then the change is a carried patch (`docs/agent-rules.md`, "Upstream repositories are read-only").

How a fix carried here as patches becomes an upstream pull request a maintainer can review. Which carried patches are candidates at all, and whether a bump or a deletion sheds one first, is the `carried-patches` skill; checking open pull requests across OpenROAD, ORFS and OpenSTA for actionable items and reviewer inactivity (`@bazel-orfs//tools/upstream_prs`) is the `upstream-prs` skill. The carried patches churned where churn was cheap; the pull request is the settled change, told to someone who has never seen bazel-orfs.

## 1. One commit per concern

A carried series records the order things were found in: a feature, a fix to it, a lint fix, another fix. The pull request records the concerns: one commit each, each building and passing its own tests, in an order where each one only adds.

Build the series from snapshots rather than by rebasing the history: on a fresh branch off upstream's tip, for each concern, check out the final state of the files that concern owns (`git checkout <final> -- <paths>`, or an edit of a shared file down to that concern's part) and commit. The last commit's tree must equal the final tree; `git diff <final> HEAD` empty is the check. Then run each commit's own tests at that commit.

Ordered by the human as one pull request per concern, the series is split across pull requests; a pull request that needs another's unmerged change says so and stays a draft (`dogfooding`, rule 6).

## 2. Written for the upstream reader

Commit messages and the pull request body say what the change does and why, in upstream's terms. Scrub the bazel-orfs bookkeeping: carried patch numbers, "carried", ladder rows, our branch names, the order things were found in. One link to the bazel-orfs pull request that is the integration test is enough context.

The title and body follow the repository's own pull request template and title convention, read at the source each time (`upstream-templates`). Within the template's sections, the body leads with the number: what the change buys, measured, in a table if there are several designs. Then one line per commit. Then what the tests check.

The tests check intended behaviour, not golden output (`dogfooding`, rule 5); a new `.ok` or `.defok` is a review comment waiting to happen.

## 3. Upstream's lint, with upstream's own tools

Lint with the tools upstream wires up, at CI's pins, never with the ones installed here: a host `clang-format`, `clang-tidy`, `tclint` or `black` is another version with another configuration, and each finding CI catches instead is a round trip of tens of minutes and a papercut commit under review. On OpenROAD that is `bazelisk run //:fix_lint` and clang-tidy as a Bazel aspect (`docs/contrib/LintTargets.md`); on ORFS, the versions its CI configuration names, installed in a venv under `tmp/`. Lint every commit, on a local throwaway merge with upstream's master.

[reference-lint.md](reference-lint.md) has the commands and their traps, and the checks that are not linters: OpenSTA's hand style and its Bazel build inside an OpenROAD tree, the Security-Scan word list, and the trailer a CLA-gated repository refuses. Read it before the first push.

## 4. A pull request's lifecycle

**Draft first.** Open the pull request as a draft. Correctness evidence that takes hours can come after it is opened; it may fail, and a draft says that is possible. While it is a draft, rewrite freely and force-push: squash, reorder, fix commits in place, so the series stays one commit per concern.

**`/review` on the draft, where it is available.** The bot reviews the draft before any human reviewer sees it, so its nits are fixed in the commits that own them rather than piled on as papercut commits under review:

1. Open the draft.
2. Read whether the account may post `/review` there, each time, since access changes: `gh api repos/<owner>/<repo> --jq .permissions.push` is `true` with write access, and openroad-review skips a `/review` from anyone without it, saying so only in its run log (`docs/agent-rules.md`, "Review bots"). Where it is `true`, comment `/review` on the draft; the bot takes it on a draft.
3. Verify, answer and resolve every finding (§5); a taken one is fixed in the commit that owns it and force-pushed. Post `/review` again only when the fixes changed more than the nits.
4. Mark it ready (`gh pr ready`) once CI is green and every bot thread is answered.

Where `/review` is not available, skip steps 2 and 3: the draft goes ready on the same condition, and leaving draft is what asks for the bot's review where it runs automatically.

**Ready by itself.** An ordered pull request leaves draft without waiting for the human once CI is green and every bot thread is answered (§5). It stays a draft only while evidence is pending or while it is stacked on another unmerged pull request (`dogfooding`, rule 6).

**Merge commits once it is out of draft.** From then on, new commits only: bring upstream's master in with a merge commit, never a rebase or a force-push, so a reviewer's comments stay attached to what they read.

**`pr-head` red because of CI.** Reviewers skip a pull request whose `CI-Public/pr-head` is red. When it is red for a reason in CI rather than in the change (a flake, a stale base), push a merge of upstream's master, or an empty `git commit -s --allow-empty` when master has not moved, until it is green. `pr-merge` red with `pr-head` green is left alone: it waits for the dependency or a rerun.

**QoR limits within noise.** When a flow test trips `metrics_limits` by an amount within the run-to-run noise, report the numbers on the pull request and leave the limits alone; rebaselining is the maintainers' call.

## 5. Bot review: verify, answer, resolve

Every review-bot comment is verified, answered and resolved, as
`docs/agent-rules.md` ("Review bots: trust, but verify") says. A finding that
is taken goes into the commit that owns the concern while the pull request
is a draft, and into a new commit once it is out of draft.

## 6. The carried patch stays put while the pull request settles

Review does not mirror into the carried patch; it retires at the bump onto the merged pull request. When it may change before then is the `carried-patches` skill, "While an upstream pull request is open".
