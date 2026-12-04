# Contributing

1. Never commit to `main`. Enable the hook once per clone: `git config core.hooksPath .githooks`.
2. Branch from `main`: `feature/<topic>`, `fix/<topic>`, `docs/<topic>` or `chore/<topic>`.
3. Use Conventional Commits: `feat(cob): ...`, `fix(intake): ...`, `test(...)`, `docs(...)`, `ci(...)`, `chore(...)`.
4. Open a pull request and merge only when tests pass. Use a merge commit so the branch history stays visible.

## Branch protection

GitHub does not offer branch protection or rulesets on private repositories under the free personal plan.
Direct pushes are therefore blocked locally by `.githooks/pre-push` and detected on the server by the
`main-guard` workflow. On a paid plan, also enable "Require a pull request before merging" for `main`.
