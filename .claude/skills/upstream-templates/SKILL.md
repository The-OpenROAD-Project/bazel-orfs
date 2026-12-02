---
name: upstream-templates
description: >-
  Before writing an issue, a pull request or its title for a repository that is not
  bazel-orfs (OpenROAD, ORFS, OpenSTA, yosys, the BCR, ...), find that repository's own
  templates and rules at the source, at that moment, and follow them: the pull request
  template, the issue templates and forms, the contributing and git guides, the title
  convention its history shows. Never from memory and never from a copy here; they change.
  Use when opening or rewriting an upstream issue or pull request, when a maintainer asks
  for "the template" or "the guidelines", and from the upstream-pr and openroad-issue skills.
---

> **Repo**: Run from the bazel-orfs root with `gh`. It only reads upstream; writing the issue or pull request still needs the human's order (CLAUDE.md, "Upstream repositories").

A maintainer who has to ask for the template has already spent a review on
the shape instead of the change. Each upstream repository says how it wants
issues and pull requests written; read it at the source each time, because
it changes, and do not copy it into this skill, a memory or a script. This
skill says where to look and how to apply what is there, nothing about what
it says.

ARGUMENTS: $ARGUMENTS

## 1. Find the rules, at the source, now

For the repository `R` (`owner/name`), read from its default branch:

- `gh api repos/R/community/profile` names the pull request template and the
  contributing guide when GitHub finds them; a `null` does not mean there
  are none, so also list:
- `gh api repos/R/contents/.github` and `gh api repos/R/contents/.github/ISSUE_TEMPLATE`:
  `PULL_REQUEST_TEMPLATE.md` (any case, or a `PULL_REQUEST_TEMPLATE/`
  directory of several), issue templates (`*.md`) and issue forms
  (`*.yml`/`*.yaml`), and `ISSUE_TEMPLATE/config.yml`, which can turn off
  blank issues or send a kind of report elsewhere.
- `CONTRIBUTING.md` at the root or under `docs/`, and the guides it links
  to: a git or developer guide often holds the commit and title convention, and `AGENTS.md` holds rules written for agents.
- The organisation's `.github` repository, when the repository has no
  template of its own: GitHub uses its templates as the default.
- The title convention by example: `gh pr list -R R --state merged --limit 30 --json title`
  and `git log --oneline` in the clone. A written rule wins over the
  examples; the examples settle what the rule leaves open.

Read a file with `gh api repos/R/contents/<path> --jq .content | base64 -d`,
or from a fresh fetch of the clone in `tmp/`. A clone that has not been
fetched today is not the source.

## 2. Apply them

- **Pull request body**: the template's headings, verbatim and in its order,
  each filled with the change's own content. A section that has nothing is
  filled with "None." rather than deleted, unless the template says to
  delete it.
- **Checkboxes** are claims. Tick one only after checking it is true of this
  pull request (the commit's sign-off, the CI checks, the test run). One
  that cannot be true as written, such as a build command bazel-orfs does
  not run, is reworded to what was done, never ticked as written.
- **Issue forms**: `gh issue create` does not render a form. Write each
  form field's label as a heading, in the form's order, fill the required
  ones, and add the labels the form would have set. When `config.yml`
  sends a kind of report elsewhere (a discussion, another repository), go
  there.
- **Title**: the repository's convention, as found in step 1, and a
  summary that says what the change is for, not how it was found.
- **Everything else this repository's rules require still holds**: the
  Confidentiality purge, no Claude session links (`docs/agent-rules.md`),
  `upstream-pr` for the commits and lint, `openroad-issue` for the
  reproducer. Where upstream's template asks for something they forbid,
  such as an internal link, leave it out and say nothing about it.

## 3. When a maintainer asks for the template

Rewrite the title and body of the pull request asked about, reply on the
thread that it is done, and follow the template from then on. Rewriting
other open pull requests is the human's call.
