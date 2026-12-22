---
summary: Where new code goes, how existing files are changed, and how the implementation steps are planned
level: must
status: active
---

# Code Generation

## CODE-01: Change existing files in place, never beside a copy

**Rule:** When the change alters something that already exists in a file, edit that file. Never create a variant of it next to the original, such as a `_new`, `_modified`, `_v2`, or `copy` file.

**Why:** A copy beside the original leaves two versions that drift, and nobody knows which one runs.

**Verify:**
- No file in the change duplicates an existing file under a variant name
- Changes to existing behavior are in the file that held that behavior

## CODE-02: Put code where the project's structure puts it

**Rule:** Place source, tests, configuration, and build files where the project's existing layout puts them, and in a new project keep source, tests, and configuration apart. Never put source, test, or build files in the documentation folder. Code snippets inside a document are fine.

**Why:** Code in the wrong place is not built, not tested, or shipped as documentation.

**Verify:**
- Each new file follows the layout of its neighbors, or the stated layout of a new project
- The documentation folder gained no source, test, or build file

## CODE-03: Plan the steps layer by layer, each with its tests

**Rule:** When the change spans more than one layer or component, plan it as numbered steps per layer, for example domain logic, interface, data access, user interface, data migrations, documentation, and deployment files, and give each code step its own tests. Name in the plan which existing files each step changes and which it creates.

**Why:** Tests planned after the code are skipped first, and a plan that does not separate changed files from new ones invites duplicates.

**Verify:**
- Each code step has tests in the same step or the next one
- The plan separates files to change from files to create
- No layer the change touches is missing from the plan

**Level:** should

## CODE-04: Build on dependencies that exist

**Rule:** Implement a step only after the interfaces, schemas, and components it uses exist or are part of the same change, and match their actual contracts. When a dependency is missing, implement it first or report the gap.

**Why:** Code written against an interface that does not exist yet compiles against a guess and breaks when the real one lands.

**Verify:**
- Each call into another component matches that component's actual interface
- No step depends on a component that neither exists nor is part of the change

**Level:** should

## CODE-05: Give interactive UI elements a stable way to be found

**Rule:** When the change adds interactive UI elements, such as buttons, inputs, links, and forms, make each one locatable in a way that survives unrelated changes: by its accessible role and name, or by a test identifier such as a `data-testid` attribute where the project uses them. Follow the project's convention, and never rely on values generated per render.

**Why:** Tests that locate elements by text that changes, position, or generated IDs break on every unrelated change.

**Verify:**
- Each new interactive element can be located by an accessible role and name or by a test identifier
- Locators follow the project's convention and do not change between renders

**Level:** should
