---
summary: Checks for diagrams, structured data, Markdown, and links before a file is written
level: must
status: active
---

# Content Validation

## VALID-01: Validate structured content before writing it

**Rule:** Check embedded Mermaid, JSON, YAML, and Markdown before the file is written. Use a parser or linter when one is available.

**Why:** Content that does not parse breaks the rendering or the tool that reads it, and the error often surfaces far from its cause.

**Verify:**
- JSON and YAML parse
- Code fences are opened and closed, and none is nested inside another
- Headings do not skip a level
- A list uses one marker style per level
- Mermaid node IDs use only letters, digits, and underscores, quotes in labels are escaped, and no string or bracket is left open

## VALID-02: Draw ASCII diagrams with basic characters and even lines

**Rule:** ASCII diagrams use only `+`, `-`, `|`, `^`, `v`, `<`, `>`, letters, digits, and spaces. Every line of a box has the same width, corners are `+`, and alignment uses spaces, never tabs.

**Why:** Box-drawing characters and tabs render differently across fonts and tools, and the diagram falls apart.

**Verify:**
- The diagram contains no box-drawing or arrow symbols outside the allowed set
- The diagram contains no tabs
- All lines of each box have the same character count

**Level:** should

## VALID-03: Give a text alternative for a complex visual

**Rule:** Pair a complex diagram with a short text version of the same content.

**Why:** Not every reader, terminal, or tool renders diagrams, and a diagram that fails to render loses its content.

**Verify:**
- Each complex diagram has a text version nearby that carries the same steps or relations

**Level:** should

## VALID-04: Make every link and reference resolve

**Rule:** Every file path, internal link, and heading anchor points at something that exists, or that the same change creates. Use paths relative to the file or to a stated root.

**Why:** A broken reference sends the reader, or the agent, nowhere, and usually goes unnoticed until someone needs it.

**Verify:**
- Each referenced file exists
- Each anchor matches a heading in its target
- No two files load each other in a loop

## VALID-05: Keep one language within a document

**Rule:** Write a document, including its headings, examples, and messages, in one language. Identifiers, commands, and file names keep their original form.

**Why:** Mixed languages make a document harder to read and to search.

**Verify:**
- Prose, headings, and examples share one language

**Level:** should

## VALID-06: Fall back instead of blocking

**Rule:** When content fails validation and cannot be fixed, replace it with a simpler form, such as a text list in place of a diagram, say that you did, and continue.

**Why:** A rendering problem should not stop the work it decorates.

**Verify:**
- Content that could not be fixed was replaced, not written broken
- The output mentions each replacement

**Level:** should
