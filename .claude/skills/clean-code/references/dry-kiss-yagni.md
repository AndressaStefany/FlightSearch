# DRY, KISS, YAGNI

Three simplicity principles. When they conflict, prefer the version with less
code that is still easy to read.

## DRY: Don't Repeat Yourself

- **What it is:** Every piece of knowledge (a business rule, an algorithm, a
  constant) has one single source of truth in the codebase.
- **What to do:**
  - Extract blocks, conditions or snippets that differ only by names or
    values into one shared function, parameterised by what differs.
  - Replace repeated literals with one named constant.
  - Derive values instead of copying them (generate from a schema, compute
    from a config).
  - Do not merge code that only *looks* alike but changes for different
    reasons: that is coincidental duplication, and merging it couples
    unrelated concerns. Wait for the third occurrence when unsure.
- **How to check:**
  - Run a duplicate-code detector or grep for repeated snippets and literals.
  - Ask "if this rule changes, how many places must I edit?" More than one
    is a violation.

## KISS: Keep It Simple, Stupid

- **What it is:** The simplest solution that works is the best one. Code is
  read far more often than it is written.
- **What to do:**
  - Prefer built-in language and standard-library features over custom code.
  - No factory for simple objects, no abstraction with a single
    implementation, no inheritance where a function suffices.
  - No clever tricks (dense one-liners, bit hacks, unreadable patterns) where
    plain code reads clearly.
  - Use guard clauses and early returns instead of deep nesting.
- **How to check:**
  - Could a newcomer understand the unit in under a minute?
  - Count layers of indirection between the caller and the real work; each
    must earn its place.
  - Abstractions (interfaces, base types, factories) with exactly one
    implementation or caller.
  - Run a complexity tool (cyclomatic or cognitive complexity) and flag high
    scores.

## YAGNI: You Aren't Gonna Need It

- **What it is:** Build only what the current requirement needs, not what
  might be needed later.
- **What to do:**
  - Delete unused parameters, options, dead branches, unreachable code and
    functions with zero callers.
  - No configuration points, plugin systems or generic layers "just in case".
  - Add flexibility when a second real use case appears, not before.
- **How to check:**
  - Run a dead-code / unused-symbol detector.
  - For each parameter, option or extension point, name the caller that uses
    it today. None means delete it.
  - Search for `TODO: future`, commented-out code and disabled branches.
