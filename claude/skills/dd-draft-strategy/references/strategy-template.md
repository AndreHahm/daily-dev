# Strategy Template

## Rules for Filling In

- Use the user's own words. Do not rewrite them into generic product language.
- Keep the sections this skill writes short enough to read together in under five minutes. Sections other writers added are theirs; do not shorten them.
- Write the sections in the order below, and add no sections beyond them.
- A section the user could not sharpen in two rounds is written as given, with `<!-- revisit: <what is still weak> -->` on the line under its heading. Remove the marker when a later run sharpens the section.
- A section the user chose to come back to later is written as the one line `Not answered yet.`, with `<!-- revisit: not answered yet -->` on the line under its heading; a section that already had text keeps it and gains only the marker.
- A section with an HTML comment recording its author's approval, such as `<!-- author-approved 2026-01-15 -->`, is never edited by this skill.

## Template

Write the block below, replacing every `<placeholder>` with the captured answer.

```markdown
# <Product name> Strategy

## Purpose

<One or two sentences: the user's situation and what makes it hard. No solution language.>

## Positioning

<One or two sentences: the choice the product commits to, which a neighboring product could not truthfully claim, so that the purpose becomes tractable.>

## Users

**Primary:** <user> — <one sentence: the job they hire the product to do.>

## Key Metrics

- **<Measure>** — <one-line definition>. Lives in: <where to read it>.

## Tracks

### <Track name>

<One line: the investment area.>

_Why it serves the approach:_ <one line>

## Boundaries

- <One line per thing the team is tempted by and has decided against, or "Nothing named yet.">

_Resist a change when:_ <the user's one line, completed after the rejected stress-test proposals; omit the line when none were rejected.>
```

Add a **Secondary:** line under Users only when the user named one. Repeat the measure line three to five times and the track block two to four times.

## Checklist

Before writing, check that:

- No `<placeholder>` remains.
- Key Metrics has three to five measures, each naming where it lives and none stating a current value, unless the section is marked to revisit.
- Tracks has two to four tracks, unless the section is marked to revisit.
- Boundaries is present.
- Purpose and Positioning connect: one answers the other.
- No section this skill wrote runs past four sentences, apart from Tracks.
- Every section this skill did not write, and every author-approved section, is unchanged and in its place.
