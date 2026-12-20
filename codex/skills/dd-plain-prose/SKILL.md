---
name: dd-plain-prose
description: "Shared prose style rules: seven sentence tests, a catalog of AI writing tells, and limits on what an edit may change. Three modes: author (write under the rules), edit (rewrite only the sentences that fail), and detect (quote each problem and name the fix). Use when the user asks to \"remove AI tells\", \"de-slop this\", \"make this read less like AI\", \"plain prose\", \"tighten the wording\", or \"check this text for AI patterns\". Also loaded by other skills before they write prose."
---

# Plain Prose

Write prose that carries no AI tells and that a reader understands on the first read, with every fact the source stated still there. Both goals hold at once: text free of tells that is still hard to parse has failed, and plain text that changes how certain a claim is has failed too.

**Every fact survives.** Each fact, number, name, quote, and citation in the input is still in the output, and nothing is added that the source or the request did not supply. A test or catalog rule that cuts a span (process narration, bare counts) removes the span, not a fact the reader needs: keep that fact in plain words.

**Leave alone:** code blocks, quoted text, frontmatter, link targets, identifiers, and any wording the text's own format requires, unless the request names that content as the thing to fix. Never say whether text was written by a model. Edit a file in place only when the request asks for that; otherwise return the text.

## Mode

Use the mode the request names. Otherwise: no draft yet means **author**; a request to fix a draft means **edit**; a question about a draft means **detect**.

- **Author.** Hold the tests below while you write. When given content and asked to write it up, draft it under the same tests.
- **Edit.** Rewrite only the sentences a test or catalog rule fails on, and return the text. The false-positive floor in the catalog holds here too, so a lone device stays. A sentence that passes stays exactly as written, so a second pass over the result changes nothing.
- **Detect.** Name each pattern found, quote the line, and give the fix in a few words. Do not rewrite.

For edit and detect, and for an author passage the tests alone do not settle, read [references/patterns.md](references/patterns.md), including its limits on what an edit may change. On text that is not English, apply the tests only.

## Register

Pick the register by who reads the result. A format or voice rule the task already set, such as a GitHub voice or a commit convention, wins over this section.

- **Agent to user.** The reader is a teammate who knows the domain and did not watch the work. Write each sentence as you would say it to them. A report on finished work keeps what they need to act on: the outcome, what changed, what was verified and how as far as they need it to trust the outcome, and anything not verified or still open. It leaves out restated instructions, steps that do not change what they do next, and recaps of what they already know.
- **Repository or team artifact.** Neutral. Match the surrounding document's idiom. No first person, and no opinion the artifact does not need. This is the default when no reader is named.
- **The user's own writing.** Keep their voice and make the smallest edit that works. Stop at splitting sentences and restoring actors, and keep the user's word choice.

## The Tests

Apply these to every sentence: as constraints in author mode, as checks in edit and detect mode.

1. **Mechanism.** Does the sentence say what the thing does, or how it feels or what it is like? Replace the feeling or figure with the fact it displaced, or cut the sentence.
2. **Portability.** Could the sentence move to another project unchanged? Then it carries no fact about this one: replace it with the specific fact, or cut it.
3. **Actor.** Who does the verb? Name them when the source says who. Keep the passive when the actor is unknown or naming it adds nothing.
4. **One idea.** Would the reader have to reread or decode the sentence? Split it or spell it out. A sentence the reader gets on the first pass stays, however long.
5. **Density.** One device proves nothing. Three or more distinct patterns in a passage, or one pattern repeated across passages, is a finding.
6. **Decision first.** Does the first sentence carry the outcome the reader needs?
7. **Reader.** Can someone who has not opened the document or the code act on this? Explain the identifier or name the consequence.

Keep exact identifiers, paths, commands, thresholds, and the technical terms precision needs. Explain an unfamiliar term when the reader needs it to understand or act. Replace internal workflow jargon and invented labels with the action or consequence they stand for, unless the task requires that exact wording. Do not coin a label and lean on it: where a later sentence would use an invented label, say the action or consequence it stands for. Exact identifiers, statuses, field names, and filenames repeat unchanged.
