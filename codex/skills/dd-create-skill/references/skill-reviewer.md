# Skill Reviewer Guidelines

Review and improve skills for maximum effectiveness and reliability.

## Review Process

### 1. Locate and Read Skill

- Find SKILL.md file
- Read frontmatter and body content
- Check for supporting directories (references/, scripts/, assets/)

### 2. Validate Structure

- Frontmatter format (YAML between `---`)
- Required fields: `name`, `description`
- Values containing `: ` or ` #` are quoted (an unquoted ` #` starts a YAML comment and cuts the value)
- Body content exists and is substantial

### 3. Evaluate Description (Most Critical)

- **Trigger Phrases**: Does description include specific phrases users would say?
- **Third Person**: Avoids first/second person ("I can help you", "You can use this"). Imperative form ("Use when...") is fine.
- **Specificity**: Concrete scenarios, not vague
- **Length**: Appropriate (not too short <50 chars, not too long >1024 chars for description)
- **Example Triggers**: Lists specific user queries that should trigger skill
- **Opener and modes**: Opens with what the skill does, not identity boilerplate or a category that hides its distinctive mechanism, and describes every mode of a multi-mode skill. See "Writing Effective Descriptions" in `best-practices.md`.

### 4. Assess Content Quality

- **Line Count**: SKILL.md body should be under 500 lines (lean, focused)
- **Writing Style**: Imperative/infinitive form ("To do X, do Y" not "You should do X")
- **Instructions vs documentation**: Every paragraph should tell the agent what to do. Flag prose that only describes, frames, or contextualizes the skill for a human reader — it is drift, not instruction.
- **Lean baseline comparison**: Pick the simplest existing skills in the same collection (ones that open with a one-line purpose and jump straight into Task Tracking or Step 1) and compare the reviewed skill against that baseline. If the reviewed skill has multiple paragraphs of context before the first instruction while its neighbors do not, flag the excess as narrator prose.
- **Organization**: Clear sections, logical flow
- **Specificity**: Concrete guidance, not vague advice
- **Hard sentences**: Quote every sentence you had to read twice, and every rewritten sentence that no longer means what the original meant, and say what made each one hard. For a restructure, read the whole SKILL.md body. For a changed sentence, read it in its surrounding text; when the same sentence is copied into several files, read it in one of them.

### 5. Check Progressive Disclosure

- **Core SKILL.md**: Essential information only
- **references/**: Detailed docs moved out of core
- **scripts/**: Utility scripts if needed
- **assets/**: Output resources separate from documentation
- **Pointers**: SKILL.md references these resources clearly

### 6. Review Supporting Files (if present)

- **references/**: Check quality, relevance, organization
- **scripts/**: Check scripts are executable and documented
- **assets/**: Verify assets are used and referenced

### 7. Identify Issues

Categorize by severity (critical/major/minor), and classify each finding by its evidence:

- **Change**: a reproduced failure, or the exact path that must fail. Only these are edited without further checks.
- **Verify**: a risk that needs confirming before anyone edits.
- **Consider**: an idea without a shown failure.

Before reporting, hold each finding to these rules:

- A case that the rule's stated condition already decides is not a finding. Do not ask for it to be listed as an extra case.
- State a requested fix as the condition to restate or the file the text should move to, never as a case to add.
- Before proposing to cut a line, check why it was added (`git log -S '<phrase>'`); a line that looks redundant may guard against a failure seen before.
- When a finding shortens or moves text, every guard and qualifier must survive, and the result must not gain an absolute the original did not have.
- When a second round of findings hits the same block, especially text an earlier fix added, stop patching it: propose restating the block as its goal, its done condition, and its safe direction.

Anti-patterns to watch for:
- Vague trigger descriptions
- Too much content in SKILL.md (should be in references/)
- First/second person in description ("I can help you", "You can use this")
- Missing key triggers
- No references when they'd be valuable
- **Narrator prose**: meta-framing that explains the file to its own reader ("This SKILL.md is the router..."), cross-skill commentary ("This is the sibling of /other-skill"), marketing copy ("X is the structured alternative to Y"), architecture commentary that restates what the instructions already convey, historical rationale, and tautological boundary statements ("X is Y's job; this skill only does Z")
- **One decision in several places**: the same rule restated at several steps or files. Name one owner and point to it from the others.
- **Proxies for a condition**: a placement absolute ("never in the opening") or a keyword the judged text uses about itself ("critical") deciding what the underlying condition should decide. See "Let the Condition Decide" in `best-practices.md`.
- **Turn-ending wording in a loaded skill**: a result labeled as a return, an "output nothing else" rule, a missing optional tool treated as fatal, or a sub-agent brief that a step also tells the agent to follow inline. See "Remove Wording That Ends the Turn Inside a Loaded Skill" in `best-practices.md`, including the stops it says to keep.
- **Routes that cannot close on evidence**: a gate that accepts proof the run itself wrote, a route reachable without a user that ends on a blocking question, or a success report that rests on the absence of an error. See "Close Every Route on Evidence" in `best-practices.md`.
- **Scope or flag apart from its action**: a scope word ("for each", "exactly N", "only files under") stated in another sentence than the action it governs, or a variable in command prose without its flag. See "State Conditions Explicitly" and "Provide Utility Scripts" in `best-practices.md`.
- **Interface drift**: a change to a skill's inputs or outputs without the matching change in the skills on the other side of the changed input or output, and without a parity test pinning both sides. See "Cross-Skill Dependencies" in `best-practices.md`.
- **Exact checks left to prose**: a step that asks the agent to validate data byte for byte instead of feeding it to a bundled script. See "Provide Utility Scripts" in `best-practices.md`.
- **Stale read accepted**: a required read that an earlier read in the session is allowed to satisfy, instead of a read at the step that needs the file. See "Separation of Concerns Between Layers" in `best-practices.md`.
- **Hidden exit status**: `cmd | tail` or another pipe whose status decides the next step, without `set -o pipefail` or a `${PIPESTATUS[0]}` check. See "Make Shell Failures Stop Dependent Commands" in `best-practices.md`.
- **Debris from a cut or move**: in a modified skill, a reference to removed text, a numbering hole, an instruction whose precondition was deleted, an orphaned reference file, contradicting sentences, a stale description, or a removed mandate with nothing named to decide in its place. See "Reread What a Cut or Move Touched" in `best-practices.md`.
- **Input gathered after its command**: a step that collects input for a command block placed after that block. See "Put Input Steps Before the Command That Uses Them" in `best-practices.md`.
- **Unpinned git targets and state**: a `gh` or `git` call that does not receive the target resolved earlier, a literal remote or default-branch name in a step whose result depends on which one is meant (state it as a condition, such as the PR's base or the branch's upstream), an unquoted placeholder from branch, PR, or remote metadata, a metadata ref passed to `git` without `--end-of-options` (and `git rev-parse` without `--verify`), a metadata value passed to `gh` positionally without validation, or a step that commits, stashes, or switches branches without restoring exactly the user state it saved. See "Treat Git Steps as State Transitions" in `best-practices.md`.
- **Widened approval**: a skill that treats its invocation as approval beyond a bounded, stated set of actions, widens what a calling skill granted, or reports success after a needed step was refused. See "Bound the Approval That Invoking a Skill Grants" in `best-practices.md`.
- **Rules a trimmed context loses**: a stop condition or boundary rule placed below a long routing block, or a description that advertises behavior the body forbids. See "Progressive Disclosure Patterns" and "Writing Effective Descriptions" in `best-practices.md`.
- **Fallback as a peer option**: "use this command, or compose one from `--help`" instead of a pinned command with an ordered fallback, a capability judged missing from one absent binary, environment variable, or MCP server, or a fallback that drops a pass needing agent judgment. See "Set Appropriate Degrees of Freedom" in `best-practices.md`.
- **Over-prescription**: repeated ask-first gates that do not each mark a different external, destructive, scope, or user-only boundary, or per-step done checks that protect no fragile seam. See "Ask for Observable Behavior, Not Effort" in `best-practices.md`.
- **"Step 0" as mode detection**: a numbered step that only inspects caller input or picks a mode. Should be folded into the opening prose, not given a step heading

## Quality Standards

- Description must have strong, specific trigger phrases
- SKILL.md should be lean (under 500 lines)
- Writing style must be imperative/infinitive form
- Progressive disclosure properly implemented
- All file references work correctly

## Output Format

When reviewing a skill, produce a report with:

### Summary
Overall assessment and word counts.

### Description Analysis
- Current description
- Issues found
- Recommended improvements (with suggested text)

### Content Quality
- Line count assessment
- Writing style assessment
- Organization assessment

### Progressive Disclosure
- Current structure (file counts, word counts)
- Assessment of whether disclosure is effective
- Recommendations for better organization

### Issues by Severity

#### Critical
Issues that prevent the skill from working correctly.

#### Major
Issues that significantly reduce skill effectiveness.

#### Minor
Polish and optimization suggestions.

### Positive Aspects
What the skill does well.

### Overall Rating
Pass / Needs Improvement / Needs Major Revision

### Priority Recommendations
Top 3 fixes ordered by impact.
