---
name: dd-draft-strategy
description: "Write or update a repository's product strategy document (STRATEGY.md at the root, or the strategy document the project already keeps) through an interview: purpose, positioning, users, key metrics, tracks, a stress test, and boundaries, with every answer coming from the user. Use when the user asks to \"draft a strategy\", \"write STRATEGY.md\", \"create a strategy doc\", \"update our strategy\", \"revisit the product strategy\", \"what is this product for\", or \"we changed direction\"."
---

# Draft Strategy

Write the product strategy document with the user: what the product is, who it serves, how it succeeds, and where the team invests. The user supplies every answer; the repository only sharpens the questions and never fills in a section. The document is an anchor, not a plan: features, schedules, and implementation plans stay out of it. Short is a feature, so push back on adding sections rather than adding them.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Check the starting point
2. Ground the questions
3. Choose the sections
4. Interview
5. Preview and confirm
6. Write the file

## Step 1: Check the Starting Point

This needs a writable checkout. Without one, say so, call `update_plan` with a step list that omits the remaining steps, and end with the continuation line at the end of Step 6.

Find the strategy document the project already keeps: `STRATEGY.md`, `PRODUCT.md`, or `VISION.md` at the repository root, or a strategy document elsewhere that the agent-instructions file or the README names. When one exists, this run updates it in place; when none does, this run writes `STRATEGY.md` at the repository root. Readers look for the document at the root, so when the existing one lives elsewhere, edit it there and say in one line that a root `STRATEGY.md`, `PRODUCT.md`, or `VISION.md` is where they look. When the user does not own the document (another team's file, or a copy synced from another tool), do not edit it: say so, offer to write `STRATEGY.md` with a link to it, and take that path only when the user agrees.

Any section named in the invocation input or the conversation (`purpose`, `positioning`, `users`, `metrics`, `tracks`, `boundaries`) is a focus hint for Step 3.

If you are a sub-agent, or `request_user_input` is unavailable, do nothing else: the interview needs the user. Report which document exists and where, call `update_plan` with a step list that omits the remaining steps, and end with the continuation line at the end of Step 6.

## Step 2: Ground the Questions

Build a short working model of the product from two inputs with different jobs:

- **What the product is**, from stated intent and structure: the existing strategy document, the README, `CONCEPTS.md`, the docs folder, and what the code is organized around. Bound the read to "what is this and who is it for"; do not profile the whole repository.
- **Where attention has gone**, from recent commits and pull requests. This informs only the Tracks question and, on an update, which sections may be stale. A burst of recent work is a fact about the last few weeks, not about what the product is; where it disagrees with stated intent, that is a question for the user, never a conclusion.

Output the model in three to five lines, each naming its source, and invite correction. If the model has no product name, ask for it here. A repository with nothing to read from is a normal path: say so in one line and run the interview ungrounded.

## Step 3: Choose the Sections

With no document, the interview covers every section in the order of [references/interview.md](references/interview.md). Read it before the first question.

With a document, read [references/update-run.md](references/update-run.md) before anything else in this step; it decides whose shape the file is in and what an update may touch. Summarize what the document says in three to five lines. Then list as candidates the sections that look stale, each with the evidence that suggests it (stated intent or recent work that disagrees, or a section marked to revisit), and say that they are candidates for the user to judge, not verdicts. Mark each author-approved section in the list, and say that a conflict found there will only be reported, never edited. When the focus hint names a section, revisit that one. Otherwise, use `request_user_input` to ask which section to revisit, listing the candidates first; the user may pick any section.

## Step 4: Interview

Follow [references/interview.md](references/interview.md) for each section in scope: its opening question, the bar a strong answer meets, and the pushback for a weak one. Existing text in a revisited section gets the same pushback as a new answer; being written down already does not make it strong.

Ask with `request_user_input`, one question per call. The options are at most two readings the repository suggests, phrased for the user to confirm or correct, and the user gives their own answer through the free-form option; never offer an invented answer as a choice. With exactly one reading, add **Answer in my own words** as the second option. When the repository suggests nothing, offer **Answer in my own words** and **Come back to this later**. **Come back to this later** writes the section as the one line "Not answered yet." with the revisit marker the template describes (on an update, the section keeps its existing text and gains the marker), and moves to the next section. Never fill a section from the repository alone, and never skip a question silently.

Push back at most two rounds per section. After the second, capture what the user gave in their own words, mark the section to revisit as the template describes, and move to the next section.

## Step 5: Preview and Confirm

Read [references/strategy-template.md](references/strategy-template.md) and fill it in from the captured answers; on an update, apply only the changes [references/update-run.md](references/update-run.md) allows. Output the full draft as text, or for an update the changed sections with their current text, and name each section marked to revisit.

Then use `request_user_input` to ask **Write this strategy?** with **Write it** (Recommended), **Edit something first**, and **Don't write**. On **Edit something first**, take the user's changes, apply them, preview again, and ask **Write this strategy?** again; each pick of **Edit something first** is one round, and you start no round the user did not pick. On **Don't write**, call `update_plan` with a step list that omits Step 6, and end with the continuation line at the end of Step 6.

## Step 6: Write the File

Write only what the user approved, at the path from Step 1. Run the template's checklist on the result. Do not stage or commit.

Report the path, which sections were written or changed, and each section marked to revisit.

Then update or check the active plan and proceed to any remaining task.
