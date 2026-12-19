# CONCEPTS.md Glossary

`CONCEPTS.md` at the repository root defines the words that mean something specific in this project, so instructions, skills, and docs can use a term without redefining it. A term enters only when a lesson from the session surfaces it; the file is created the first time one does. Do not seed it with terms the session did not touch.

## What Earns a Slot

A term qualifies when its meaning here is precise enough that a new contributor would need it defined to follow conversations, issues, or code, and it is a concept of its own rather than a property of one already defined. General programming vocabulary and everyday English do not qualify, however often they are used.

## One Term per Concept

When the project uses several words for one concept, pick the best one as the entry and list the others on an aliases line under its definition: `*Avoid:* booking, appointment`. A dropped synonym is not a retired term; the surviving entry carries its meaning. When the team settled that two words often used interchangeably mean different things, record that as one line under `## Flagged Ambiguities` at the end of the file.

## The File Stands on Its Own

Each entry teaches its concept to a reader with nothing else open. Leave out:

- file paths, class and function names, table names, and library calls;
- numbers and values that change, such as thresholds, counts, and enum values: state the behavior, not the number;
- status, dates, and owners;
- links to pull requests, issues, chats, or roadmaps;
- claims tied to a version ("currently uses X, moving to Y").

When an entry needs another project-specific term to make sense, that term needs an entry too.

## Per Entry

One sentence defines what the term means here and what sets it apart from its neighbors. A term with rules that are not obvious, such as a lifecycle or an ownership rule, gets a second paragraph for those rules. When the entry relates to another defined term, the sentence states how (owns, contains, depends on) and bolds that term the first time it appears. Bold only terms the file defines.

```markdown
### Reservation
A future commitment to seat a **Party** at a set date and time.
*Avoid:* booking, appointment
```

Cluster related terms under `##` headings once the file has more than a few; a flat list is fine while it is small.

## Changing an Entry

A lesson may also sharpen an existing entry, fold an entry into the one that carries its meaning (naming the old term there as an alias or as replaced), or retire it. Retire only on positive evidence that the concept is gone, naming what replaced or removed it; code that no longer exists is not such evidence, because an entry is meant to outlive its implementation. A retired term readers will still meet in old material gets one line under `## Retired` at the end of the file; otherwise delete it. Act only on what this session showed; do not audit the rest of the file.

When creating the file, start it with `# Concepts` and one line saying it holds the project's shared vocabulary and grows as lessons surface terms.
