---
summary: Using the project's own terms and keeping its glossary current
level: should
status: active
---

# Terminology

## TERM-01: Use the project's terms

**Rule:** Name things with the terms the project already uses. Take them from the project's glossary, `CONCEPTS.md` at the repository root when it exists, and otherwise from the code and docs.

**Why:** Two names for one thing make readers wonder whether they are two things, and they make search miss half the matches.

**Verify:**
- Code, docs, and plans in the change use the project's terms
- No concept in the change goes by two names

## TERM-02: Add a new term instead of coining a synonym

**Rule:** Do not invent a new name for a concept that already has one. When the project keeps a glossary and a change introduces a concept it lacks, add the term and a short definition to the glossary in the same change.

**Why:** A glossary that lags behind the code stops being trusted, and synonyms multiply quietly.

**Verify:**
- No new name duplicates an existing term
- Where the project keeps a glossary, each new concept in the change has an entry

## TERM-03: Keep a defined term to its meaning

**Rule:** Do not use a defined term loosely for a neighboring concept. When it is unclear which term applies, ask.

**Why:** A defined term used for the wrong thing is worse than an undefined one, because readers trust it.

**Verify:**
- Each defined term is used in the meaning its glossary entry gives
