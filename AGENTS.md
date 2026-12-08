# Web-view working agreement

Communicate with the user in Portuguese. Write repository documentation, issue
content, and pull request text in clear, natural English. Apply the `dev-quality` skill before writing code.
The user's instructions take precedence when a convention conflicts with them.

## Project and development conventions

`web-view` drives real Chrome through CDP using Playwright's sync API. It
provides the `web_view.cdp` Python library and a `web-view` CLI. Public library
API is defined by `web_view.cdp.__all__`; underscore-prefixed modules are
internal. Python 3.11 or newer is supported. Use `uv` for package management.

- Library modules live in `src/web_view/cdp/`, grouped by lifecycle,
  connection, navigation, interaction, files, state, snapshots, console,
  network, evaluation, window management, and capture regions.
- CLI commands live in `src/web_view/cli/`, including the `do` and `tab`
  subpackages. The bundled skill lives in `src/web_view/skill/`. Tests live in
  `tests/`, with shared fixtures in `tests/conftest.py`; ADRs live in
  `docs/adr/`.
- Wait for state changes instead of fixed delays. Timeouts are upper bounds.
  Select CDP pages using `cdp.find_page`, never `context.pages[0]`, because
  Chrome exposes auxiliary targets.
- Capture UI states as paired PNG and ARIA YAML snapshots with
  `cdp.dual_snapshot` when saving both forms. Public helpers take the Playwright
  `Page` or `BrowserContext` as their first positional argument.
- Use test-driven development for features and fixes: first write and run a test
  that fails for the expected reason, then implement the minimum change, run
  the quality gate, and refactor only where useful. Keep commits grouped by
  concern when the user has authorized them.
- The `dev-quality` skill is the source of truth for naming, source comments,
  size limits, formatting, and testing. Do not bypass hooks or suppress lint
  findings instead of fixing them.

Run the quality gate before handing off changes:

```bash
uv run --extra dev pytest tests/ -q
uv run --extra dev ruff check src/ tests/
uv run --extra dev ruff format --check src/ tests/
uv run --extra dev pre-commit run --all-files
uv run web-view --help
```

The pre-commit configuration pins the `dev-quality` `check-all` hook. Use
`uv run --extra dev ruff format src/ tests/` to apply formatting when needed.

## Issue workflow

- Work on one issue at a time. Use a separate branch or worktree based on the
  current `main` and preserve existing work.
- Name branches `<type>/<slug>-<issue-number>` using `feat`, `fix`, `chore`,
  or `design`. Use `Refs #N` for partial or design-only PRs and `Closes #N`
  for complete implementations. Keep PR titles in `<type>: <subject>` form.
- For a `needs-design` issue, document the decision, alternatives, and
  acceptance criteria in an ADR before implementation. The design PR references
  the issue; after it is merged, update the issue's criteria and label before
  implementation. Ready `bug`, `enhancement`, and documentation issues can
  proceed directly to implementation.
- Track work on GitHub Project 16 using its Backlog, Design, In progress, and
  Done statuses. Use existing repository labels; verify them before use.
- When a task ends, remove any worktrees created for it and clean up their Git
  registrations. First verify that they are no longer in use and preserve any
  uncommitted or otherwise unrecorded work. Keep branches when needed; do not
  leave temporary worktree directories beside the main project.
- Keep commits small and grouped by concern. Only create a commit when the user
  has authorized committing the current work; do not infer authorization from
  the preference for granular commits alone.
- Do not force-push, run `git reset --hard`, delete another person's branch,
  or rewrite shared commits without user authorization. Do not close an issue
  outside its normal PR-merge closure without user authorization.
- Open a pull request for the user to review and show it in the user's existing
  work-profile Chrome window through CDP. Do not merge it automatically. Wait
  for the user to merge or explicitly request a merge.
- Keep the original PR description as the initial description of the change.
  Record subsequent corrections and their validation as PR comments so the
  sequence remains visible. Do not rewrite the description to add corrections.
- When validation finds a defect in the current PR, correct it in that PR when
  appropriate. Track unrelated defects in separate issues after checking for
  duplicates; do not expand the implementation scope without authorization.

## Delegated development pilot

This is a pilot workflow. Expect to refine the briefing, handoff, and validation
as evidence from more issues shows where the process can save time or tokens
while maintaining quality.

- When using this workflow, the coordinating agent briefs a fresh Codex CLI
  session running GPT-6.1 Terra at `high` effort. Run it in a clearly named tmux
  session visible in iTerm, on an isolated worktree based on the current `main`.
  Give it the GitHub issue to read, the project rules, and only the extra context
  it needs to implement and verify the requested scope. The development agent
  owns the implementation and runs the project's pinned quality checks before
  handing it off.
- Keep one development tmux session, pane, and iTerm window for the issue. Run
  the initial turn with `codex exec --json`, record its exact thread ID, and
  keep the pane after the process exits (`remain-on-exit`). For a correction,
  use `tmux respawn-pane` on that pane with `codex exec resume <thread-id>` in
  the same worktree. Keep the same model and effort, give it only the new
  evidence and requested correction, and record each turn separately. Check
  that the previous turn has ended before resuming it. Start a new development
  thread only when the original cannot be resumed and record the reason.
  When the local `web-view-terra` launcher is available, use
  `web-view-terra run <worktree> <run-directory> <briefing-file>` with the same
  worktree and run directory and a new briefing file for each correction.
- Use local completion detection. The launcher records the process exit status,
  final report, and Codex event log, then signals the coordinating agent via
  tmux. Use an overall deadline and retain the records after the session ends.
  The coordinating agent checks the delivery and handles a failure, timeout, or
  incomplete result before starting validation. Revisit conversation events if
  a future workflow needs to resume after the coordinating turn closes.
- After development, launch a fresh test agent in a separate tmux session and
  follow Independent headed validation below. Give the test agent the installed
  skill, scenario, and success criteria. Keep the implementation briefing and
  development transcript out of its context so it can find its own path.
  Give it the candidate executable's path when an older installation could also
  be on its `PATH`.
- Require the test agent's final report to identify the executable it ran and
  the version it verified. Have it confirm that it read the installed `SKILL.md`
  and give its path and stated version when available. It should describe the
  browser setup, scenarios, outcomes, and evidence.
  Ask it to distinguish defects from unverified behavior and report any
  workaround or environment mismatch. Confirm the report matches the expected
  candidate before accepting the handoff.
- Reuse one dedicated Chrome instance for the pilot's headed tests and
  diagnostics. If it must be replaced, close the pilot's instance before
  starting another. Preserve any browser sessions the user already had open.
- Record elapsed time and available token usage by phase, handoff delays,
  coordinator interventions, rework, and the independent test outcome. Use those
  observations to propose and check improvements over comparable issues.

## Independent headed validation

- Before presenting an implementation as ready for review, test it with a fresh,
  independent Codex session that reads the installed web-view skill and a
  concrete test scenario. Give the session the intended behavior and success
  criteria without supplying implementation details that would bias its check.
- Do not force a successful path by supplying the exact commands, selectors,
  fixes, or workarounds an agent should discover. Give it the task, necessary
  fixture access, safety boundaries, and expected outcome. Observe its choices;
  a guided reproduction can diagnose a failure but does not validate that a
  fresh session can independently complete the task.
- Use natural user requests and give the agent freedom to explore, subject to
  safety and time limits. Vary scenarios when practical and evaluate whether
  guidance generalizes; do not tune the skill, help, implementation, or prompt
  solely to pass a specific fixture or a prescribed sequence of actions.
- Evaluate improvements against varied cases, including situations where the
  first inspection is sufficient, further investigation is justified,
  JavaScript is useful, or available evidence cannot establish a cause. Judge
  correctness, safety, and effort in context rather than rewarding a fixed
  command sequence or treating every additional inspection as waste.
- Treat isolated successful runs as evidence for the tested situations, not
  proof of general improvement. Prefer broadly useful changes over instructions
  tailored to one observed failure; retain meaningful uncertainty in reports.
- When an agent takes an unproductive or invalid path, determine whether the
  skill, CLI help, or implementation needs improvement. Make the appropriate
  changes and repeat the original scenario in a new session without embedding
  the discovered solution in its instructions. Report unresolved limitations.
- Run the relevant scenario in a visible Chrome session, using the updated local
  CLI and skill. Reproduce the original motivation where practical and safe;
  include success, failure, and timeout or ambiguity cases when applicable.
  Use a generic local fixture when the real scenario cannot be safely repeated.
- Preserve existing browser sessions, tabs, drafts, and application data. Use
  bounded waits and an overall deadline; monitor the session and interrupt it if
  it loops, stalls, or behaves unexpectedly. Report what was verified and any
  limitations. Correct defects in the open PR or create a separate issue when
  appropriate, then repeat independent validation for affected behavior.
- Show each independent agent test in a clearly named, fresh tmux session in
  iTerm so the user can watch. Before starting the next test, close the previous
  test's iTerm window and tmux session after verifying they are no longer running
  work. Never close unrelated terminal windows or sessions. Keep the new test's
  scrollback separate so its actions can be reviewed easily.
- Run the project's automated tests and quality checks as well. Independent
  browser validation complements those checks; it does not replace them.

## Version and documentation

- Follow Semantic Versioning: patch for fixes without public surface changes,
  minor for backward-compatible features, and major for breaking changes.
  While the version is `0.y.z`, bump the minor version for breaking changes and
  mark them as breaking in the changelog.
- Do not bump the version for changes that do not affect the installed package,
  such as documentation outside the bundled skill, `AGENTS.md`, tests, or CI.
- Make one version bump per pull request. Use pre-release versions such as
  `0.17.0-rc.1` and `0.17.0-rc.2` for review builds; do not tag them. Set the
  final version in the PR before it merges.
- Review and update the version, `CHANGELOG.md`, README, bundled skill, and
  relevant CLI help whenever the change affects them. Keep examples aligned with
  actual behavior. Keep only unreleased changes under `## [Unreleased]` and give
  each release its own `## [X.Y.Z] - YYYY-MM-DD` section.
- Test changes from an open PR with an isolated CLI and skill installation. The
  coordinating agent updates the user's default CLI and skill only after the
  user confirms the PR was merged into `main`. Verify the merge and update from
  the merged `main`, then verify both installed versions and preserve the
  configured skill source and symlink. Tick only acceptance criteria actually
  completed after the PR merges.
- After every merge that bumps the version, release that version without a
  separate approval step. Create an annotated tag on the merge commit and use
  its changelog section for the release notes:

  ```bash
  git checkout main && git pull
  git tag -a vX.Y.Z -m "vX.Y.Z: <one-line summary>"
  git push origin vX.Y.Z
  gh release create vX.Y.Z --verify-tag --title "vX.Y.Z: <one-line summary>" \
    --notes-file <version-changelog-section-file>
  ```

  Never move, delete, or reuse a published tag or version. Correct a mistake in
  a new patch version.


## Public repository and private context

- Never identify a private client, employer, project, organization, URL, account,
  data, or screenshot in public issues, PRs, comments, or fixtures. Generalize
  the motivating scenario while retaining enough detail to reproduce the problem
  before and after the change.
- For backlog issues, include the motivation, a reproducible generic example,
  acceptance criteria, and a reminder to review the skill, version, README, and
  relevant CLI help. Check for duplicates before creating an issue.
