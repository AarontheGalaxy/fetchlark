# Contributing to Fetchlark

Thank you for considering a contribution. This document describes how to set up
the project, what is expected of a change, and what will be checked before a
pull request is merged.

## Getting set up

```bash
git clone https://github.com/AarontheGalaxy/fetchlark.git
cd fetchlark
make install
```

Verify the environment:

```bash
make cli
make test
```

FFmpeg must be installed and on `PATH`. See the Requirements section of the
[README](README.md) for per-platform instructions, and
[docs/development.md](docs/development.md) for the full development guide.

## Branch naming

Use a short, hyphenated branch name prefixed by the kind of change:

```
feat/queue-concurrency-limit
fix/progress-eta-rounding
refactor/extractor-format-mapping
test/settings-validation
docs/troubleshooting-ffmpeg
chore/bump-ruff
```

Branch from `main`. Keep one logical change per branch.

## Commit convention

Commits follow the Conventional Commits format:

```
<type>: <imperative summary, lower case, no trailing full stop>

<optional body explaining why, wrapped at 72 columns>
```

Permitted types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`.

Rules:

- One commit per logical feature. The application must run at every commit —
  no "work in progress" commits that leave the tree broken.
- The summary describes the change, not the file touched.
- Reference an issue in the body when one exists (`Refs #12`).

## Required checks before opening a pull request

One command runs everything CI runs, in the same order:

```bash
make check
```

That is `lint` (ruff check and ruff format --check), `typecheck` (mypy strict),
`cov` (pytest with the 80% coverage floor) and `audit` (pip-audit against the
locked dependencies). Windows users run the same command; `make.bat` takes the
same targets. CI runs these as four parallel jobs, with the tests on Ubuntu and
Windows against Python 3.12 and 3.13, so a local failure is a guaranteed CI
failure.

A passing run prints `All checks passed!`, `N files already formatted`,
`Success: no issues found in N source files`, a pytest summary with no failures
and coverage at or above 80%, and `No known vulnerabilities found`.

## Code expectations

- **Layering is not negotiable.** `core/`, `config/` and `storage/` must not
  import PySide6, directly or transitively. A ruff rule and a runtime test both
  enforce this; do not add ignores to work around them.
- **yt-dlp is used as a library.** No `subprocess` calls to a downloader binary.
- **Every public function** has type hints and a docstring.
- **No `print()`**, no bare `except`, no magic numbers. Constants belong in
  `src/fetchlark/core/constants.py`.
- **User-facing text** goes in `src/fetchlark/strings.py`, never inline.
- **Tests never touch the network.** yt-dlp is mocked; the socket module is
  blocked by an autouse fixture. A test that needs a real request is a test
  that needs redesigning.
- New behaviour in `core/`, `config/` or `storage/` ships with unit tests. See
  [tests/README.md](tests/README.md) for the doubles, the fixtures and a worked
  example.
  `storage/` is empty today and excluded from the coverage scope; the first
  module added there should be put back into `[tool.coverage.run] source`.

## Documentation expectations

- Usage examples use placeholder addresses
  (`https://example.com/watch?v=PLACEHOLDER`) or explicitly openly licensed
  sources. Never a real commercial media address.
- If a change alters a flag, a configuration key, or a user-visible behaviour,
  update the matching page in the same pull request: `docs/cli.md` for flags,
  `docs/configuration.md` for settings and templates, `docs/architecture.md`
  for structural changes, `README.md` for anything a first-time reader needs.

## Code review expectations

Reviewers look for, in order:

1. **Correctness** — does it do what the description says, including the error
   paths?
2. **Layering** — does the change respect the module boundaries?
3. **Tests** — is the new behaviour covered, and does the suite stay offline?
4. **Typing** — does it pass strict mypy without new `Any` or `type: ignore`?
   An unavoidable ignore carries a comment explaining why.
5. **Clarity** — would a new contributor understand this in six months?

As an author: keep pull requests small, describe what you changed and why, and
say explicitly what you tested. Respond to every comment, even if only to say
you disagree and why. As a reviewer: be specific, distinguish blocking concerns
from suggestions, and approve once the blocking concerns are resolved.

## Out of scope

The following will be rejected regardless of implementation quality:

- DRM or Widevine handling of any kind
- Bypassing age restrictions, membership gates, paywalls, or geographic
  restrictions
- Reading, extracting, or importing browser cookies; simulating a logged-in
  session
- Rate-limit evasion, address rotation, proxy chaining for evasion purposes, or
  automated challenge solving
- Forking, vendoring, or patching yt-dlp's extractor logic

If you believe a feature you want requires one of these, open an issue to
discuss the underlying need before writing code.
