---
name: clean-branches
description: >-
  Cleans up bazel-orfs's merged branches with ./clean.sh: it fetches and prunes every remote,
  sorts each remote branch into ACTIVE (commits main does not have) or EMPTY (every commit
  already in main, the shape a rebase-merged pull request leaves), and prints the
  `git push <remote> --delete` commands for the EMPTY ones without running them. Use when the
  human asks to clean up merged or stale branches, or after a batch of pull requests merged.
---

> **Repo**: bazel-orfs. Reads with `git fetch --prune` and `git cherry`; deletes
> only what the human confirms.

## Run it

```sh
./clean.sh
```

It lists the ACTIVE branches first, then the EMPTY ones, then one
`git push <remote> --delete <branch> ...` line per remote. It deletes nothing itself.

`git cherry` compares patches, not commit ids, so a branch whose pull request was
rebase-merged (how bazel-orfs merges) comes out EMPTY. A branch that was squash-merged
comes out ACTIVE, because its commits never landed one by one. Ask GitHub before calling
such a branch live: `gh pr list --state merged --head <branch>`.

## Before anything is deleted

Deleting a remote branch is outward-facing and cannot be undone from here, so:

1. Show the human the EMPTY list and the delete commands as `clean.sh` printed them.
2. Leave out every branch that:
   - has an open pull request (`gh pr list --head <branch>`): an EMPTY branch can still
     be a pull request that is waiting to be rebased;
   - belongs to someone else, unless the human names it;
   - is on a remote that is not bazel-orfs or the human's own fork. Upstream repositories
     are read-only (`docs/agent-rules.md`), and deleting a branch counts as a write.
3. Run the delete commands only once the human has confirmed that list. Approval for
   one list does not cover the next run.

`main` and `master` never appear in the delete list (`clean.sh` skips them), and the tool
guard blocks pushing to them anyway.

## Local leftovers

`clean.sh` only looks at remote branches. A local branch or worktree under `tmp/` whose
remote branch is gone is cleaned up by hand, again only with the human's confirmation:
another session may still be working in that worktree (`git worktree list`).
