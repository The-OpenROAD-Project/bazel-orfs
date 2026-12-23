---
name: github-deprecations
description: >-
  Routes around sunset or deprecated GitHub features in gh, the GitHub API and GitHub Actions
  (Projects classic breaking `gh pr edit`, removed GraphQL fields, preview media types, legacy
  runners, Node 16 actions, set-output), with the replacement for each. Use when a gh command
  fails with a deprecation notice, when writing or touching a workflow, or when choosing an API
  call.
---

Do not use GitHub features that GitHub has sunset or deprecated, and route around them when a tool still touches one. The fix next to each item below is the one to use.

## Rule

1. A `gh` command that fails with a deprecation or sunset notice has done nothing: check before retrying (`gh pr view`, `gh api ... --jq .body`), then do the same write through the REST endpoint with `gh api`, which pins the API version.
2. Never opt back in to a sunset feature to make a command succeed (no preview `Accept` headers, no classic projects, no legacy runners).
3. When a new deprecation shows up, add it to the list below in the same change that works around it, with the error text or announcement and the replacement.

## Known deprecations and what to use instead

### `gh` and the API

| deprecated | symptom | use instead |
|---|---|---|
| Projects (classic), `projectCards` on issues and PRs | `gh pr edit` / `gh issue edit` fail with `GraphQL: Projects (classic) is being deprecated ... (repository.pullRequest.projectCards)` and leave the body unchanged | `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -F body=@file` (issues: `.../issues/<n>`); Projects v2 through `gh project` if a project is really wanted |
| GraphQL `PullRequest.timeline`, `Issue.timeline` | field removed | `timelineItems` |
| GraphQL and REST preview media types (`application/vnd.github.<name>-preview+json`) | headers ignored or rejected | plain `application/vnd.github+json` with `X-GitHub-Api-Version: 2022-11-28` (what `gh api` sends) |
| Legacy Teams API by team id (`/teams/{team_id}/...`) | 404 or deprecation header | org-scoped paths `/orgs/{org}/teams/{team_slug}/...` |
| Team discussions API | removed | GitHub Discussions |
| `docker.pkg.github.com` (GitHub Packages Docker registry) | sunset | `ghcr.io` |
| Password authentication for git over HTTPS | rejected | `gh auth login` token or SSH |
| `git://github.com/...` protocol | connection refused | `https://` or `ssh://` |
| Subversion access to GitHub repositories (`git svn`, `svn checkout`) | sunset January 2024 | git |
| Personal access tokens (classic) for new automation | still accepted, being steered away from | fine-grained tokens scoped to the repo |

### GitHub Actions

| deprecated | symptom | use instead |
|---|---|---|
| `::set-output`, `::save-state`, `::set-env`, `::add-path` workflow commands | warning, then ignored | `$GITHUB_OUTPUT`, `$GITHUB_STATE`, `$GITHUB_ENV`, `$GITHUB_PATH` |
| Node 12 and Node 16 actions (`actions/checkout@v2`/`@v3`, `actions/cache@v2`/`@v3`, `setup-python@v2`/`@v4`, `upload-artifact@v3`, `download-artifact@v3`) | runner warnings, then refusal; `upload-artifact@v3` stopped working January 2025 | Keep action majors current when editing CI. See `jobs.ci.steps[*].uses` in `.github/workflows/ci.yml` for the checkout, cache and artifact versions. |
| Node 20 actions | [GitHub removed Node 20 from Actions runners](https://github.blog/changelog/2026-09-23-node-20-is-no-longer-available-in-github-actions/) | Use action releases that support Node 24. |
| Runner images `ubuntu-18.04`, `ubuntu-20.04`, `macos-11`, `macos-12`, `windows-2019` | job never schedules or fails at startup | Use the Ubuntu image in `jobs.ci.runs-on` in `.github/workflows/ci.yml`. The `ubuntu-latest` label moves. |
| `actions/create-release`, `actions/upload-release-asset` (archived) | unmaintained, Node 12 | `gh release create` / `gh release upload` in a `run:` step |

