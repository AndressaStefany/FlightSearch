# Clean Code Principles

Each principle gives its paradigm, a description, what to do, and how to
check compliance. "OOP" and "FP" notes translate the rule between
object-oriented and functional styles; procedural and scripting code follows
whichever is closer.

## 1. Clean Code

### 1. The Boy Scout Rule
- **Paradigm:** Agnostic.
- **Description:** Leave the code cleaner than you found it, so quality rises over time instead of rotting.
- **What to do:** When editing a module, make one small cleanup: rename a variable, split an oversized function, remove a duplicate, simplify a condition.
- **How to check:** Feature diffs include small opportunistic cleanups in touched files, not only new logic bolted onto messy code.

## 2. Meaningful Names

### 2. Intention-revealing names
- **Paradigm:** Agnostic.
- **Description:** Every identifier says why it exists, what it does and how it is used.
- **What to do:** Use explicit domain names (`elapsed_time_in_days`, not `d`; `flagged_cells()`, not `get_them()`).
- **How to check:** An identifier that needs a comment to explain it is non-compliant.

### 3. Avoid disinformation
- **Paradigm:** Agnostic.
- **Description:** Names must not give false clues or contradict the implementation.
- **What to do:** Do not suffix a collection with a container type it is not (`account_list` for a set; prefer `accounts`). Avoid names that differ in tiny ways. Never use lowercase `l` or uppercase `O` as names.
- **How to check:** Container suffixes match real types; no single-letter `l`/`O`; no near-identical long names in autocomplete.

### 4. Make meaningful distinctions
- **Paradigm:** Agnostic.
- **Description:** Two names in the same scope must denote genuinely different concepts.
- **What to do:** Replace number series (`a1`, `a2`) with roles (`source`, `destination`). Drop noise words (`Data`, `Info`, `Object`, `Variable`, `Table`) that add no meaning (`Customer` vs `CustomerObject`).
- **How to check:** Look for siblings differing only by noise suffixes or numbers.

### 5. Pronounceable and searchable names
- **Paradigm:** Agnostic.
- **Description:** Names can be spoken aloud and found reliably by text search.
- **What to do:** Replace cryptic abbreviations (`genymdhms`) with words (`generation_timestamp`). Replace magic numbers with named constants (`WORK_DAYS_PER_WEEK = 5`). Single letters only for tiny local counters.
- **How to check:** Read names aloud in review; grep for raw numeric literals and single-letter names living longer than a few lines.

### 6. Avoid encodings
- **Paradigm:** Agnostic (interface prefixes: OOP interfaces, FP protocols/type classes).
- **Description:** Do not embed type, scope or abstraction metadata in names; tools track types and encodings lie once types change.
- **What to do:** Remove type prefixes (`str_name`), member prefixes (`m_description`), interface prefixes (`IShapeFactory` -> `ShapeFactory`; name the implementation instead if needed).
- **How to check:** Grep declarations for `m_`, `f_`, type abbreviations, or a leading `I` on interfaces.

### 7. Avoid mental mapping
- **Paradigm:** Agnostic.
- **Description:** Readers must not translate placeholder letters into domain concepts in their heads.
- **What to do:** Use problem- or solution-domain terms instead of `a`, `b`, `r`.
- **How to check:** Any non-loop variable that makes you scroll up to recall its meaning fails.

### 8. Type names, function names, no cuteness
- **Paradigm:** OOP classes/methods -> FP types/modules (nouns) and functions (verbs/predicates).
- **Description:** Types are nouns, functions are verbs or predicates; clarity beats humour.
- **What to do:** Name types with nouns (`Customer`, `Account`), avoiding `Manager`, `Processor`, `Data`, `Info`. Name functions with verbs (`post_payment`) or `is`/`has` predicates (`is_posted`). Prefer named constructors (`Complex.from_real_number(23.0)`) to overloads. Replace slang (`whack()`) with literal actions (`kill()`).
- **How to check:** Type names with verbs or `Manager`/`Processor` suffixes; functions with slang or noun names.

### 9. One word per concept, no puns
- **Paradigm:** Agnostic.
- **Description:** One term per abstract operation across the codebase; never one term for two different operations.
- **What to do:** Pick one verb (`fetch` *or* `get`, not both plus `retrieve`). If `add` sums values, use `insert`/`append` for collections.
- **How to check:** Audit public APIs for synonyms doing the same thing, or one verb doing different things.

### 10. Domain names and meaningful context
- **Paradigm:** Agnostic.
- **Description:** Use computer-science names for technical concepts and business names for domain logic. Group loose variables into structures for context.
- **What to do:** Use pattern names (`JobQueue`, `AccountVisitor`) where they fit. Group `street`, `city`, `zip` into an `Address` instead of prefixing each with `addr`. Strip project prefixes (`GSDAccountAddress` -> `Address`).
- **How to check:** Clusters of variables passed together with a shared prefix; types prefixed with the app acronym.

## 3. Functions

### 11. Small functions, shallow blocks
- **Paradigm:** Agnostic.
- **Description:** Functions are very small (2-15 lines, rarely over 20) with minimal nesting.
- **What to do:** Keep `if`/`else`/loop bodies to about one line, usually a helper call. Nest at most 1-2 levels.
- **How to check:** Flag functions over ~20 lines or nested deeper than 2 levels.

### 12. Do one thing, one level of abstraction (stepdown rule)
- **Paradigm:** Agnostic.
- **Description:** A function performs only steps one abstraction level below its name; files read top-down, one level per function.
- **What to do:** Separate high-level orchestration from low-level string/data handling. Place callers directly above callees.
- **How to check:** If the function splits into commented "sections", or you can extract a sub-function whose name is not a restatement of its body, it does more than one thing.

### 13. Polymorphism over switch statements
- **Paradigm:** OOP -> FP: higher-order functions, protocols/type classes, dispatch maps. (Pattern matching over a closed sum type is idiomatic in FP when you add functions more often than variants.)
- **Description:** Repeated branching on a type tag violates single responsibility and open/closed.
- **What to do:** Keep one branch inside a factory that builds polymorphic objects (OOP) or selects behaviour functions (FP); callers dispatch through an abstract signature.
- **How to check:** Multiple `switch`/`if-else` chains on the same tag or enum across the codebase.

### 14. Function arguments
- **Paradigm:** Agnostic (FP: currying turns multi-argument functions into chains of single-argument ones).
- **Description:** Fewer arguments are easier to read and test: 0 is best, 1-2 fine, 3+ avoided. Boolean flag arguments are forbidden.
- **What to do:** Bundle related arguments into a record (`make_circle(center, radius)`). Split flag functions into two named ones (`render_for_suite()`, `render_for_single_test()`). Encode argument order in names (`assert_expected_equals_actual(expected, actual)`).
- **How to check:** Flag functions with more than 2-3 parameters or any boolean parameter.

### 15. No side effects, no output arguments
- **Paradigm:** Native to FP (pure functions, immutability); enforced in OOP to avoid hidden temporal coupling.
- **Description:** A function never secretly mutates external state, globals or its arguments. Arguments are inputs, not outputs.
- **What to do:**
  - *FP:* Pure functions take immutable values and return new ones; I/O and mutation live at the system edges.
  - *OOP:* Mutate the owning object (`report.append_footer()`), not a parameter (`append_footer(report)`).
- **How to check:** Functions that modify a parameter, mutate global/static state, or trigger hidden lifecycle changes (`check_password()` starting a session).

### 16. Command-query separation
- **Paradigm:** Agnostic (FP: all functions are queries; commands are explicit effect values).
- **Description:** A function either does something (changes state) or answers something (returns data), never both.
- **What to do:** Split `set(attr, val) -> bool` into a query (`attribute_exists(attr)`) and a command (`set_attribute(attr, val)`).
- **How to check:** Functions that return a value *and* mutate state; state-changing calls inside `if (...)` conditions.

### 17. DRY and structured programming
- **Paradigm:** Agnostic.
- **Description:** Remove duplicated logic. Single-exit is unnecessary in small functions when early returns read better; `goto` stays forbidden.
- **What to do:** Extract duplicated algorithms into shared or higher-order functions. Use early guard returns in small functions.
- **How to check:** Duplicate-code detector; one rule change requiring edits in several blocks. See [dry-kiss-yagni.md](dry-kiss-yagni.md).

## 4. Comments

### 18. Explain yourself in code
- **Paradigm:** Agnostic.
- **Description:** Comments do not fix messy code and rot into lies; code expresses intent.
- **What to do:**
  - *Delete:* commented-out code, change logs, author bylines, closing-brace comments (`} // end if`), banners (`// ===`), markup in comments, noisy docs on internal code, comments explaining *what*.
  - *Refactor:* turn commented blocks into well-named functions or explanatory variables.
  - *Keep:* legal headers, regex examples, non-obvious trade-offs or intent, warnings of consequences, `TODO`s, public API docs.
- **How to check:** Grep for commented-out code, `end` brace markers, and comments restating the next line.

## 5. Formatting

### 19. Vertical and horizontal formatting
- **Paradigm:** Agnostic.
- **Description:** Layout communicates grouping, scope and precedence.
- **What to do:**
  - *Vertical:* small files (at or under 300 lines here). Blank lines between concepts, related lines dense, variables declared near use, callers above callees (newspaper metaphor).
  - *Horizontal:* lines at or under 80-120 chars, spaces around low-precedence operators, no manual column alignment, strict indentation.
  - *Team:* one automated formatter for the whole repository.
- **How to check:** Formatter and linter run in CI; flag oversized files and long lines.

## 6. Objects and Data Structures

### 20. Data abstraction and data/object anti-symmetry
- **Paradigm:** OOP vs FP/procedural.
  - *OOP:* objects hide data behind behaviour (no 1-to-1 getters/setters); easy to add new types.
  - *FP:* immutable passive records with exposed fields and no methods, processed by separate pure functions; easy to add new functions.
- **Description:** Choose one pole per type; hybrids get the worst of both.
- **What to do:** Never mix business methods with public fields or full getter/setter suites. Keep transfer objects passive; put business rules in separate behaviour units.
- **How to check:** Domain types holding both complex business methods and getters/setters for every field.

### 21. Law of Demeter
- **Paradigm:** OOP -> FP: pass the exact data slice needed instead of traversing a root state (`state.user.profile.settings.theme`).
- **Description:** A unit does not navigate the internals of the objects it uses ("talk to friends, not strangers").
- **What to do:** Replace train wrecks (`ctx.options().scratch_dir().absolute_path()`) by asking the direct collaborator for the high-level action (`ctx.create_scratch_file_stream(name)`). Fluent pipelines over pure data are fine.
- **How to check:** Multi-dot chains crossing distinct domain objects.

## 7. Error Handling

### 22. Errors over return codes, isolated handlers
- **Paradigm:** OOP/imperative exceptions -> FP `Result`/`Either` composed with `map`/`flat_map`.
- **Description:** Error handling must not obscure normal logic.
- **What to do:**
  - Use exceptions or typed result values, not integer/enum status codes.
  - Define the failure boundary (try/catch/finally or result pipeline) first.
  - A function that handles errors does nothing else: extract the guarded body and the handler into their own functions.
  - Put operation context in messages; wrap third-party errors into one domain error type.
  - Never swallow errors silently.
- **How to check:** Nested `if status == OK` checks; business logic mixed inside or after error handlers; empty handlers.

### 23. Special case, never return or pass null
- **Paradigm:** OOP null object / special case -> FP `Option`/`Maybe`, empty collections, defaults.
- **Description:** Returning or passing null-like values causes crashes and clutters callers with checks.
- **What to do:** Return empty collections or a special-case value carrying default behaviour. Do not pass null-like values into functions by default.
- **How to check:** Frequent null checks in business logic.

## 8. Boundaries

### 24. Isolate third-party code, write learning tests
- **Paradigm:** Agnostic.
- **Description:** Protect the domain from external APIs (libraries and not-yet-built subsystems) behind clean boundaries.
- **What to do:** Wrap generic or vendor types in thin domain adapters. Write learning tests against third-party libraries to verify understanding and catch breaking upgrades.
- **How to check:** Third-party types do not appear in internal domain signatures or return types.

## 9. Unit Tests

### 25. TDD, clean tests, F.I.R.S.T.
- **Paradigm:** Agnostic (natural in FP: pure functions need no mocks).
- **Description:** Tests are as clean as production code, read as Given-When-Then, and test one concept each.
- **What to do:** Follow the three laws of TDD (failing test before production code). Make tests:
  - **Fast**, **Independent** (no shared mutable state or order), **Repeatable** (offline, any environment), **Self-validating** (pass/fail, no manual reading), **Timely** (written just before the code).
- **How to check:** Run the suite in random order with network disabled; flag tests with unrelated assertions or heavy low-level setup.

## 10. Classes and Modules

### 26. Encapsulation, cohesion, single responsibility
- **Paradigm:** OOP -> FP: cohesive modules of pure functions around one concept, internal helpers private.
- **Description:** Classes/modules are small, cohesive and have one reason to change.
- **What to do:** Keep variables and helpers private. Every method uses most of the instance state; when subsets of methods use subsets of state, split. See [solid.md](solid.md).
- **How to check:** Describe the unit in ~25 words without "if", "and", "or", "but".

### 27. Open/closed and dependency inversion
- **Paradigm:** OOP -> FP: higher-order functions, composition, protocols; dependencies passed as parameters (partial application).
- **Description:** Extend without modifying; high-level policy depends on abstractions, not details.
- **What to do:** Depend on abstract signatures injected from outside (`Portfolio(stock_exchange)`) so test doubles plug in without touching core logic. See [solid.md](solid.md).
- **How to check:** Adding a variant edits core units; core logic constructs volatile external dependencies directly.

## 11. Systems

### 28. Separate construction from use
- **Paradigm:** OOP -> FP: build the dependency graph and configured closures at the entry point; the core pipeline knows nothing of wiring.
- **Description:** Startup wiring is decoupled from runtime business logic.
- **What to do:** Do all instantiation and wiring in the entry point, factories or a DI container, so dependencies point away from the entry point. No scattered lazy initialisation (`if service is unset: service = ConcreteService()`) inside business code.
- **How to check:** Business modules constructing service/infrastructure objects or lazily initialising them.
