# Rust

The toolchain for Rust crates and workspaces: rustup pins the toolchain; Cargo builds and tests; Clippy lints; rustfmt formats; cargo-deny checks advisories, licenses, and sources; cargo-llvm-cov measures coverage. Checked with Rust 1.100.1, Clippy 0.1.100, rustfmt 1.11.0, cargo-deny 0.22.3, cargo-llvm-cov 0.9.4, and cargo-mutants 27.1.0 on 2026-12-21.

## Toolchain

- Pin the toolchain in `rust-toolchain.toml`, at the latest stable release for a new crate, looked up before writing it:

  ```toml
  [toolchain]
  channel = "<version>"
  components = ["clippy", "rustfmt", "llvm-tools"]
  ```

  rustup applies the file to every Cargo command in the project, so contributors and CI build with the same compiler; `rustup toolchain install` installs it. An existing crate keeps its pinned toolchain and its `rust-version`.
- Create a crate with `cargo new`, which writes the current edition (2024). Commit `Cargo.lock` for applications and for libraries alike, so CI builds are reproducible.
- `Cargo.lock` is the exact pin. Declare dependencies in `Cargo.toml` with Cargo's default caret requirements (`serde = "1.0"`) in applications and libraries alike; an `=` requirement blocks compatible fixes and causes resolution conflicts.

## Lints

Add this block to `Cargo.toml` (or to `[workspace.lints.clippy]`, with `lints.workspace = true` in each member):

```toml
[lints.clippy]
pedantic = { level = "warn", priority = -1 }
unwrap_used = "deny"
expect_used = "warn"
panic = "deny"
panic_in_result_fn = "deny"
unimplemented = "deny"
allow_attributes = "deny"
dbg_macro = "deny"
todo = "deny"
print_stdout = "deny"
print_stderr = "deny"
await_holding_lock = "deny"
large_futures = "deny"
exit = "deny"
mem_forget = "deny"
similar_names = "allow"
```

Add a `clippy.toml` next to `Cargo.toml`, so tests may unwrap, panic, and print while the crate's own code stays strict:

```toml
allow-unwrap-in-tests = true
allow-expect-in-tests = true
allow-panic-in-tests = true
allow-print-in-tests = true
allow-dbg-in-tests = true
```

Clippy runs with `-D warnings`, so every lint set to `warn`, `pedantic` and `expect_used` included, blocks the build. `allow_attributes = "deny"` makes every exception an `#[expect(<lint>, reason = "<why>")]`, which fails once the lint no longer fires. Relax a lint the crate's supported Rust version or public contract conflicts with, with a comment saying why. `print_stdout`, `print_stderr`, and `exit` suit libraries; a command-line binary permits them where it needs them with `#[expect(clippy::print_stdout, reason = "<why>")]`.

## Code

- Prefer a `for` loop with a mutable accumulator to a long iterator chain, and shadow a value through its transformations instead of naming the stages (`raw_input`, `parsed_input`).
- Use `let ... else` for early returns, so the main path stays unindented.
- Write matches that break when a type changes: no `_` arm over an enum the crate owns, exhaustive `match` over `matches!`, and named fields over `..`.
- Give distinct identifiers newtypes (`struct UserId(u64)`), and model states with enums rather than boolean flags.
- Use `thiserror` for library errors, `anyhow` for application errors, and `tracing` for diagnostics.

## Commands

| Step | Command | Target |
|---|---|---|
| Install the toolchain | `rustup toolchain install` | `setup` |
| Format | `cargo fmt` | `format` |
| Check formatting | `cargo fmt --check` | `lint` |
| Lint | `cargo clippy --all-targets <features> -- -D warnings` | `lint` |
| Test without the gate, for a quick local run | `cargo test <features>` | — |
| Test with the coverage gate | `cargo llvm-cov <features> --fail-under-lines <percent>` | `test` |
| Audit | `cargo deny check` | `audit` |
| Build | `cargo build --release` | `build` |

`<features>` is the feature selection CI uses, usually `--all-features`. A workspace whose features exclude each other runs each supported combination instead.

## Supply Chain

Create `deny.toml` with `cargo deny init`, then set `[licenses] allow` to the licenses the project accepts, because the generated list is empty and rejects every dependency, the crate itself included. Give the crate a `license` in `Cargo.toml`. When an advisory is reviewed and accepted, or has no fixed version yet, add it to `[advisories] ignore` as `{ id = "<RUSTSEC-id>", reason = "<why>" }` and tell the user. Run `cargo deny check` after each change to `Cargo.lock` and before committing it, and in CI.

## Deeper Testing

- Use `proptest` for parsers, serialization, state machines, and algorithms with clear invariants.
- Run `cargo mutants` when the question is whether the tests catch faulty behavior. Each missed mutant names code no test checks.
- `cargo careful test` adds the standard library's debug assertions but needs a nightly toolchain, so it is optional.

## Pre-Commit Hooks

`cargo fmt` applies its fixes; Clippy only checks, so its suggestions are applied deliberately:

```yaml
  - repo: local
    hooks:
      - id: cargo-fmt
        name: cargo fmt
        entry: cargo fmt
        language: system
        types: [rust]
        pass_filenames: false
      - id: cargo-clippy
        name: cargo clippy
        entry: cargo clippy --all-targets -- -D warnings
        language: system
        types: [rust]
        pass_filenames: false
```

## CI

GitHub's runners have rustup. Run the `setup` target first, whose `rustup toolchain install` installs the toolchain and components `rust-toolchain.toml` names, then install cargo-deny and cargo-llvm-cov at pinned versions, and run `check` and `build`. Without a task runner, run `rustup toolchain install`, install the two tools, and run the format check, Clippy, the tests with the coverage gate, `cargo deny check`, and the build.
