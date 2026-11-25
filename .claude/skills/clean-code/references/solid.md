# SOLID

Five design principles that keep code easy to change. In functional code,
read "class" as "module" and "interface" as "function signature, trait,
protocol or type class".

## S: Single Responsibility Principle

- **What it is:** A unit (function, class, module) has one reason to change.
  It serves one actor or one concern.
- **What to do:** Split units that mix concerns, for example network access +
  parsing + storage + logging. Keep each concern in its own unit and let a
  thin orchestrator call them.
- **How to check:**
  - Describe the unit in about 25 words without "and", "or", "if", "but".
    Needing "and" means two responsibilities.
  - Names with conjunctions (`fetch_and_save`) are a red flag.
  - Ask "what changes would force me to edit this?" More than one kind of
    change (schema change *and* business rule change) means split it.

## O: Open/Closed Principle

- **What it is:** Code is open for extension but closed for modification.
  Adding a new case adds new code instead of editing existing code.
- **What to do:** Replace repeated branching on a type tag, string constant or
  enum with a dispatch table (map from key to function), polymorphism, or
  higher-order functions. Keep the single remaining branch in one factory.
- **How to check:**
  - Search for `if/else` or `switch/match` chains on the same tag in more than
    one place.
  - Ask "to add a new variant, how many existing files must I edit?" More
    than one (the registration point) is a violation.

## L: Liskov Substitution Principle

- **What it is:** Any implementation of an abstraction can replace another
  without breaking callers. Subtypes honour the contract of their base.
- **What to do:** Implementations accept at least the same inputs, return
  compatible outputs, and raise no new kinds of errors. If a variant cannot
  honour the contract, do not make it a subtype: use composition or a
  separate abstraction.
- **How to check:**
  - Look for overrides that throw "not implemented", silently do nothing,
    narrow accepted input, or add new failure modes.
  - Look for callers that inspect the concrete type before using an
    abstraction.
  - Run the same contract tests against every implementation.

## I: Interface Segregation Principle

- **What it is:** Callers should not depend on operations they do not use.
  Many small interfaces beat one large one.
- **What to do:** Split large interfaces into role-focused ones. Pass functions
  only the fields or capabilities they actually use, not a whole config or
  state object.
- **How to check:**
  - Interfaces with more than about 5 operations.
  - Implementations that leave some operations empty or failing.
  - Functions that receive a big object but read only 1-2 of its fields.

## D: Dependency Inversion Principle

- **What it is:** High-level policy depends on abstractions, not on
  low-level details. Details depend on the same abstractions.
- **What to do:** Inject dependencies (database client, HTTP client, clock,
  file system, random source) as parameters, constructor arguments or
  function arguments. Create concrete instances only at the entry point.
- **How to check:**
  - Search business logic for direct construction of infrastructure objects
    or direct calls to external services.
  - Try writing a unit test: if it needs network, disk or real time, the
    dependency is not inverted.
