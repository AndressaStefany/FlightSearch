# Tooling: Formatter and Linter

The principles are language-agnostic; enforcing them is not. Use one
automated formatter and linter per language, configured once at the
repository root and run in CI. This file lists the setup per language.

## Python: Ruff with uv

Ruff is both the formatter and the linter. Many of its rules check the clean
code principles directly.

### Setup

Add Ruff as a dev dependency of the project:

```sh
uv add --dev ruff
```

For a global command outside any project, install it as a tool instead:
`uv tool install ruff`.

Add this to `pyproject.toml`:

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = [
  "E", "W", "F",   # pycodestyle errors/warnings, pyflakes (unused names)
  "I",             # import sorting
  "N",             # naming conventions
  "B",             # likely bugs
  "UP",            # modern syntax
  "SIM",           # simplifications (KISS)
  "RET",           # clean returns
  "ARG",           # unused arguments (YAGNI)
  "ERA",           # commented-out code
  "FBT",           # boolean flag arguments
  "C90",           # cyclomatic complexity
  "PLR",           # pylint refactor: too many args/branches/statements, magic values
]

[tool.ruff.lint.mccabe]
max-complexity = 10

[tool.ruff.lint.pylint]
max-args = 3
max-branches = 8
max-statements = 20

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["PLR2004"]  # literal values are fine in test assertions
```

### Usage

Run after every edit:

```sh
uv run ruff format              # format code
uv run ruff check --fix         # lint and auto-fix what is safe
```

In CI, check without changing files:

```sh
uv run ruff format --check
uv run ruff check
```

### Rule to principle mapping

| Ruff rule | Principle |
|---|---|
| `N` | Intention-revealing names, avoid encodings |
| `PLR2004` | Searchable names: no magic numbers |
| `PLR0913` (`max-args`) | Function arguments: at most 2-3 |
| `FBT` | No boolean flag arguments |
| `PLR0915` (`max-statements`), `C901` | Small functions, do one thing |
| `ERA001` | Delete commented-out code |
| `F401`, `F841`, `ARG` | YAGNI: no unused imports, variables, arguments |
| `SIM`, `RET` | KISS: simplest control flow, guard clauses |
| Formatter | Vertical and horizontal formatting, one formatter per repo |

Do not silence a rule with `# noqa` to get green; fix the code. Disable a
rule project-wide only when it conflicts with a framework contract, and say
why in a comment.
