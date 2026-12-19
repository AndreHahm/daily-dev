# Updating an Existing Strategy Document

The meaning of each section is what readers rely on; the shape belongs to whoever created the document. Turning someone's document into this skill's template breaks what already reads it, so decide whose shape the file is in before editing.

## Whose Shape the File Is In

- **This skill's shape** when every `##` heading is one of the template's (`Purpose`, `Positioning`, `Users`, `Key Metrics`, `Tracks`, `Boundaries`), at least one is present, and no other tool's HTML-comment marker appears. This skill's own `<!-- revisit: ... -->` and `<!-- author-approved ... -->` comments are not another tool's markers. A hand-written file that copied this shape counts the same. Keep such a file in the template's shape on every write: sections in the template's order, and a missing section offered to the user, never added silently.
- **Another shape** otherwise: a hand-written document, one from another tool, a `PRODUCT.md` or `VISION.md`, or a file in this skill's shape into which someone added other sections. Read it by meaning: a section counts as present when the document expresses it anywhere, under any heading or in prose. Edit it in its own shape and wording: change only what the revisited section needs, add no frontmatter or headings it did not ask for, reorder nothing, and never repeat a meaning under a new heading. When the document already carries a section's meaning under another heading, edit that part. When it lacks the meaning entirely and the user wants it added, add it under the template's heading; contributing a section is not restructuring.

## What an Update Never Touches

- A section with an HTML comment recording its author's approval, such as `<!-- author-approved 2026-01-15 -->`. When the interview shows it is wrong, report the conflict and leave it to its author. This exclusion overrides every other edit rule here, including the smallest-edit exception below.
- A document the user does not own. Step 1 of the skill offers a separate `STRATEGY.md` that links to it instead.
- Every section not revisited in this run, whose content stays exactly as found. A stress-test result that touches such a section is reported as a candidate for a later run, not edited, even under the exception that follows. When this run learned something that makes another writer's section false, make the smallest edit that keeps its intent true, and say so in the preview.

## Finding Stale Sections

Compare every section with the working model, not only what changed since the last edit (`git log -1 --format=%cI -- <file>` gives that date): stated intent that disagrees, recent work outside the tracks, a measure whose home no longer exists, and any section marked to revisit. Name each with its evidence as a candidate. The user decides whether it is stale.
