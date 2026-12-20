# Contributing

Thanks for your interest in SQA Paper Tool. Bug reports, feature requests, questions and pull
requests are all welcome.

## The short version

- **Found a bug?** Open an issue with a bug report.
- **Have an idea?** Open an issue with a feature request.
- **Want to send code?** Open an issue first and talk it through there:
  - **Bug fixes** need a bug report issue. Link it in the pull request ("Fixes #123").
  - **Features and larger changes:** please discuss them in an issue before you open a pull
    request. This lets us agree on the approach before you spend time on it. Some changes touch
    the rules the platform is built on (what may leave the house, what agents may see), and
    those need a decision first.
  - Small things like typos, broken links or wording in the docs can go straight to a pull request.
- **Found a security problem?** Please don't open a public issue. Report it privately through
  GitHub's [private vulnerability reporting](https://github.com/nk-coding/sqa-paper-tool/security/advisories/new).

## Bug reports

A good bug report says:

- what you did, step by step, and where (which view, which kind of file or paper);
- what you expected and what happened instead;
- your browser and operating system, and whether you used a deployed instance or a local setup;
- screenshots or the browser console's errors, if you have them.

**Don't put confidential material in an issue:** no unpublished manuscripts, no paper PDFs you are
not allowed to share, no agent tokens and no `.env` contents. A small made-up example that shows
the problem is best.

## Feature requests

Describe the problem you want solved before the solution you have in mind: what you were trying to
do, and what got in the way. If you have a design in mind, sketches or a rough description of the
screens help.

## Pull requests

Before you start, make sure there is an issue for the change, as described above. Then:

1. Fork the repository and make your change on a branch.
2. Set up the development environment (below) and check that your change works in the running
   app, not only in the tests.
3. Add or update the tests. Tests are named as sentences that state the rule they guard
   (`test_a_confidential_paper_is_invisible_to_guests.py`,
   `the-file-tree-opens-one-context-menu-at-a-time.spec.ts`).
4. Update the documentation in the same pull request: the user guide in `docs/guide/`, and the
   design notes in `docs/develop/` when you change how something works.
5. Open the pull request and link the issue.

What we look for in a review:

- **Checks pass:** `uv run pytest` and `uv run ruff check` in `backend/`; `npm run test` and
  `npx vue-tsc -b` in `frontend/`.
- **English in code**, comments, commits and docs. UI text goes through vue-i18n, with every key
  in both `de` and `en`.
- **Permissive licences only.** The project is Apache-2.0. Don't add a dependency under the GPL or
  AGPL ([docs/develop/licensing.md](docs/develop/licensing.md)).
- **Agent parity.** Anything a project member can change in the UI is also available to agent
  tokens through the shared tool registry, or is listed as excluded with a reason
  ([docs/develop/agent-parity.md](docs/develop/agent-parity.md)).
- **Small, focused changes.** One concern per pull request is easier to review than several.

By contributing, you agree that your contribution is licensed under the
[Apache License 2.0](LICENSE), the licence of this project.

## Development setup

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js.

```bash
scripts/dev.sh        # Postgres, GROBID and the LaTeX compiler in Docker; API :8050, worker, web :5173
scripts/dev-stop.sh   # stop everything again
```

Without an `.env`, everything runs offline with a mock language model (`LLM_PROVIDER=mock`); see
`.env.example` for every setting. The end-to-end tests (Playwright) live in `e2e/`, and
[docs/develop/testing.md](docs/develop/testing.md) explains how to run them. The developer
documentation starts at [docs/develop/index.md](docs/develop/index.md).
