---
name: dd-document-code
description: "Add or fix docstrings and API doc comments for a diff or named files, following the project's own documentation convention, check the examples they contain with the language's tooling, and report how much of the public API is documented. Report-only use measures coverage and checks examples without changing any source or documentation file. Use when the user asks to \"document this code\", \"add docstrings\", \"write doc comments\", \"document the public API\", \"fix the API docs\", \"check documentation coverage\", or \"which public functions lack docs\"."
---

# Document Code

Write the API documentation a reader of the files in scope needs, in the project's own convention, and check each example in it with the language's tooling.

## Step 1: Determine the Scope and Mode

Determine what to document:

- If a **diff command** was provided (e.g., `git diff --cached`), the scope is the files it touches, and this run writes docs only for the declarations it adds or changes.
- If a **file list or directory** was provided, the scope is every declaration in those files.
- If **neither** was provided, use the diff of the current changes (`git diff HEAD`, plus untracked source files). When there are none, use `request_user_input` to ask which files or directories to document, or ask the user directly when it is unavailable in the current mode; when you cannot ask, as in a sub-agent, report that no scope was found and end with the line at the end of Step 5.

Leave out generated files (those with a generated-file marker such as `Code generated ... DO NOT EDIT`) and vendored or third-party code, and list them under **Unchecked** in the report.

The run is **report-only** when the request asks only for coverage, a check, or a report, or says to change no file; otherwise it **fixes**. A report-only run changes no source or documentation file in any step; caches and temporary directories that running the examples creates are fine.

## Step 2: Find the Convention

For each language in scope, take the first convention that applies:

1. One the project configures: a docstring linter setting (such as Ruff's or pydocstyle's `convention`), a doc-comment lint plugin, a `tsdoc.json`, or a documentation generator's settings (such as Sphinx with Napoleon).
2. The style most existing doc comments in the scope's files and their package already use. A file that consistently uses another style keeps its own.
3. The convention the development standard names for the language. When a language is still undecided after the first two, run the `$dd-dev-standards` skill for its files to read the documentation convention its references name for that language, even though this run changes only documentation. Take nothing else from it: make no change, ask no question, and write no report for it, then continue with this step.
4. The language's own format: TSDoc for TypeScript, JSDoc for JavaScript, Go doc comments, rustdoc, and comment-based help for PowerShell.

State the convention used for each language and which of these decided it, in one line each.

## Step 3: Inventory the Public API

List each public declaration in the scope's files: each public module or package (its module docstring, package comment, or `//!` crate doc), and what the language or the project exports, such as the names in `__all__` when a Python module defines it and otherwise names without a leading underscore, exported Go identifiers, `pub` Rust items, and a package's entry points. Classify each as **documented**, **missing**, or **wrong**: its doc contradicts the signature or the behavior, names a parameter that no longer exists, or misses an error it raises, a return value, or a side effect a caller must know. Read the code each doc describes before classifying it.

In diff mode, the inventory and the coverage cover the whole files the diff touches, and Step 4 writes only for the declarations the diff adds or changes. Document a private declaration only when the request asks for it.

## Step 4: Write the Documentation

In a report-only run, change nothing and go on to Step 5.

For each public declaration in scope that is missing or wrong, write or correct its doc in the convention from Step 2, and change no code apart from the Go examples below:

- Open with one line that says what it does or returns, from a caller's point of view.
- Write each section the convention requires. Fill it with what the signature does not say, such as units, valid ranges, preconditions, the errors raised and when, side effects, and ownership; where a parameter needs nothing beyond its name and type, keep its entry as short as the convention allows.
- Add an example only when the usage is not obvious from the signature, and only one that Step 5 can check. In Go, an example is an `Example<Name>` function with an `// Output:` comment in the package's `example_test.go`, the one kind of code this skill adds.
- Leave existing examples as written; Step 5 checks them and reports failures.
- Leave out history, callers, and anything that restates the code. Keep every comment a tool reads, such as directives, suppressions, type comments, and doctests, and every license header.

## Step 5: Check the Examples and Report

Check the examples the scope's documentation holds: those in its doc comments, and Go `Example` functions in its packages' test files. Use the command for each language, run through the project's own environment, such as `uv run` or its package manager:

| Language | Command |
|---|---|
| Python | `python -m doctest -v <file>`, or `pytest --doctest-modules <files>` when the project tests with pytest |
| TypeScript or JavaScript | Write each example to a file in a temporary directory (`mktemp -d "${TMPDIR:-/tmp}/daily-dev-doc-examples.XXXXXX"`), importing the documented module by its absolute path. Beside it, write a `tsconfig.json` that `extends` the project's `tsconfig.json` by absolute path when it has one, `include`s only the example files, sets `rootDir` to the temporary directory, sets `typeRoots` to the project's `node_modules/@types`, and, for JavaScript examples, sets `checkJs`. Then run the project's compiler with `tsc --noEmit -p <that tsconfig.json>`. This type-checks the example; it does not run it. |
| Go | `go test -run '^Example' -v <package>`. An example without an `// Output:` comment is only compiled, not run. |
| Rust | `cargo test --doc -p <crate>`. Doc tests run only for library targets, so the examples of a crate with only a binary stay unchecked. |

A language without a row has its examples listed under **Unchecked**. An example passes only when its command checked it and reported it passing, and fails only when its command checked it and reported it failing. One the command reports no result for, as when collection finds none or an import does not resolve, stays unchecked, and a failure outside the examples, such as a coverage gate, changes no example's result.

In a fixing run, correct or remove each example this run wrote that fails or stays unchecked; report an existing example that fails, with its error, instead of changing it. When the project configures a docstring or doc-comment linter, run it on the changed files and fix what this run introduced.

Then report:

- **Coverage**: per file, the public declarations documented before and after this run, as counts, then each one still missing, public entry points first.
- **Changes**: the docs and Go examples written or corrected, with their files (fixing runs only).
- **Examples**: each example command, its exit status, and for each example whether it passed, failed (with its error), or stayed unchecked (with the reason); a Go example without `// Output:` counts as compiled.
- **Unchecked**: the files left out, and the conventions, examples, or linters that could not be settled or run.

Then update or check the active plan and proceed to any remaining task.
