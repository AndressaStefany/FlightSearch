---
name: clean-code
description: Language-agnostic clean-code rules for ALL code work, in any language or paradigm (OOP, functional, procedural, scripting). Use every time you write, edit, refactor or review code. Covers SOLID, DRY/KISS/YAGNI and the Clean Code principles (naming, functions, comments, formatting, data, errors, boundaries, tests, classes/modules, systems), each with what to do and how to check compliance.
---

# Clean Code

Apply these principles to every file you write or touch, whatever the
language. Translate each rule to the idioms of the language at hand: a
"class" may be a module, a record plus functions, a trait/protocol, or a
script file.

Priority when rules pull against each other: **KISS and less code win.** A
pattern that adds more code than the smell it removes is over-engineering.
Never refactor behaviour you cannot verify; keep public interfaces unless the
user agrees to change them.

## Summary

| Topic | Core idea | Reference |
|---|---|---|
| SOLID | One reason to change, extend without editing, honour contracts, small interfaces, depend on abstractions | [references/solid.md](references/solid.md) |
| DRY / KISS / YAGNI | One source of truth, simplest thing that works, build nothing speculative | [references/dry-kiss-yagni.md](references/dry-kiss-yagni.md) |
| Clean Code principles | Meaningful names, small functions, few comments, tidy layout, clear data, explicit errors, isolated boundaries, clean tests, cohesive modules, wiring separated from use | [references/clean-code-principles.md](references/clean-code-principles.md) |
| Tooling | One formatter and linter per language, run after every edit and in CI | [references/tooling.md](references/tooling.md) |

Read the reference file for the topic you are working on. When reviewing,
read all of them.

## Quick rules

- Names reveal intent; no cryptic abbreviations, encodings or magic numbers.
- Functions are small (about 20 lines max), do one thing, nest at most 2
  levels, take at most 2-3 arguments, no boolean flag arguments.
- No hidden side effects; a function either changes state or answers a
  question, never both.
- Pure core, I/O at the edges. Prefer immutable data.
- Comments explain *why*, never *what*. Delete commented-out code.
- Expected failures are values or specific errors with context; never swallow
  errors; never return or pass an absent value where a default, empty
  collection or optional type fits.
- Wrap third-party code behind thin domain adapters.
- Files at or under 300 lines; one automated formatter and linter for the
  repo, run after every edit (setup per language in
  [references/tooling.md](references/tooling.md), e.g. Ruff with uv).
