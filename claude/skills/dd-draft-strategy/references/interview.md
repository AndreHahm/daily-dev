# Strategy Interview

Each section here maps to one section of [strategy-template.md](strategy-template.md). Ask them in this order. The stress test runs after Tracks and before Boundaries, because Boundaries is drawn from it; on an update that revisits one section, it runs only when the user asks for it or when Boundaries is the section revisited. On an update, a stress-test result that touches a section outside the run's scope is reported as a candidate for a later run, not edited.

## Overall Rules

1. **Ask, don't prescribe.** The substantive answers are the user's. Offer only readings the repository suggests, for the user to confirm or correct.
2. **Push back once, at most twice.** When an answer is weak, name the specific problem and ask a sharper question. When the second answer is still weak, capture what the user gave and mark the section to revisit. Do not let the interview spiral.
3. **Quote the user back.** When challenging an answer, use the user's own words; a paraphrase softens the challenge.
4. **Keep each answer to one to three sentences.** When the user writes a paragraph, ask which sentence matters most.
5. **Don't name the pattern.** The user does not need to hear "that's a vanity metric"; ask the sharper question that follows from it.
6. **Ground the question, not the answer.** When the working model bears on a section, open with what it suggests ("The README describes this as X. Is that the problem?") and let the user confirm or correct it. When an answer contradicts what the repository states, say so ("The README says X; you said Y. Which is it?"), and capture the user's answer.

## 1. Purpose

**Opening question:** "What problem does this product solve, and what makes that problem hard?"

A strong answer names a specific situation the user is in and what makes it hard now, and is falsifiable: you could tell the difference if the problem went away.

Pushback:

- **A goal stated as the problem** ("we need to grow revenue"): "That's a goal. What in the world makes it hard to reach? Whose situation are you changing?"
- **A vague wish** ("people need better tools for X"): "Whose situation, doing what? What do they try today, and why doesn't it work?"
- **A symptom** ("users leave after a month"): "What happens in their world that makes them stop caring?"
- **Too broad**: "Narrow it to a situation you can affect: which users, doing what, and when does it hurt most?"
- **Shaped like a feature** ("there's no good way to do X"): "That's a missing feature. What outcome would it give the user?"

**Capture:** one or two sentences naming the situation and what makes it hard. No solution language.

## 2. Positioning

**Opening question:** "Given that problem, what is your approach: the choice that makes it tractable?"

A strong answer is a choice that rules out alternatives, is general enough to guide many decisions and specific enough to rule some out, and reads like "we win by doing X differently", not "we do these things".

Pushback:

- **Values** ("we move fast and care about customers"): "Those apply to any team. What are you doing differently from the other products the user could pick?"
- **A feature list**: "What bet makes you pick those features over others?"
- **A product description** ("we use automation to do X"): "Every competitor could say that. What choice inside it are you betting on that they aren't?"
- **The goal restated** ("to lead the market"): "How does the product win?"
- **Several approaches at once**: "Which one organizes the others?"
- **No link to the problem**: "How does that approach solve the problem you named? If there's no line between them, one of the two is wrong."
- **Any neighbor could claim it** ("the simplest way to do X"): "Could the nearest competitor truthfully say the same? What can only you claim?"

**Capture:** one or two sentences, ideally ending in or implying "so that" plus an outcome tied to the problem.

## 3. Users

**Opening question:** "Who is the primary user, and what job are they hiring this product to do?"

A strong answer names one primary user by role or situation, not by demographic, and states the job as a concrete verb phrase. Secondary users are allowed but do not drive decisions.

Pushback:

- **Too many primary users**: "Which one drives the product decisions? The others can still benefit."
- **A demographic**: "What are they trying to do that makes them pick this up?"
- **A role without a situation**: "Doing what, and when? The situation is where the product matters."
- **A generic job** ("be more productive"): "Productive at what? What do they hire it to do?"

**Capture:** the user's name or role plus one sentence for the job.

## 4. Key Metrics

**Opening question:** "What three to five measures will tell you whether the approach is working, and where does each one live?"

A strong answer stays at three to five, mixes something that moves weekly with something that moves over months, and includes measures that would fall if the product got worse.

Pushback:

- **Vanity measures** (totals, cumulative counts): "Those can rise while the product gets worse. What moves when users get value?"
- **Too many**: "Which three to five would you stake the next few months on?"
- **Outputs, not outcomes** (shipping speed): "If the team doubled its speed and users didn't care, would that count?"
- **Can only go up**: "What rate or ratio could fall?"
- **Unmeasurable** ("delight"): "How would you check it on an ordinary Tuesday?"
- **No home**: "Where does this live today? If nowhere, can you start measuring it?"

**Capture:** three to five measures, each with a one-line definition and where it lives: an analytics tool, a database query, a dashboard, or qualitative review. Record which measures matter and where to read them, never today's values, which go stale.

## 5. Tracks

**Opening question:** "What two to four areas of work are you investing in to carry out the approach?"

A track is an area of investment that follows from the approach and holds several features, not a feature and not a to-do item. A strong answer has two to four, each clearly tied to the approach.

Pushback:

- **Features in disguise**: "What investment area does each of those live inside?"
- **Too many**: "With that many, every track is starved. Which are essential? The rest fold in or drop."
- **No link to the approach**: "How does that track serve the approach? If it's a separate bet, name it as one."
- **Too vague** ("improve the product"): "What makes this area different from the others?"
- **Only one**: "With one track there is no choice being made. What else must the product be good at?"

This is the one section where recent work helps. Offer what it shows as a question ("Most recent work is in X. Is that a track, a temporary push, or unrelated?") and take the user's answer: a burst of work does not make a track.

**Capture:** two to four tracks, each with a name, a one-line purpose, and one line on why it serves the approach.

## Stress Test

A strategy is useful only if it decides things, so test whether the captured answers do. Pose three to five concrete proposals, one at a time, aimed at the draft's weak seams: a tempting feature just off the approach, a second user pulling another way, a track that would starve another, a measure that would look good while the approach failed. Choose proposals the user could reasonably answer either way, so the answer carries information; skip any whose answer is obvious. When the working model shows a tempting direction, such as a requested feature or recent work outside the tracks, use it.

For each answer:

- The strategy already decides it the same way: confirmed; move on.
- The strategy cannot decide it, or decides it differently from the user: the approach or a track is too vague; ask the sharpening question and update that captured answer. On an update, when that section is outside the run's scope or author-approved, report it as a candidate instead.
- The user rejects the proposal: a candidate for Boundaries.

One round per proposal. Do not add sections or measures to absorb a proposal: the document already handles it, an existing section gets sharper, or it becomes a Boundaries line.

## 6. Boundaries

**Opening question:** "Is there anything you have decided not to do for now that the team keeps being tempted by?"

Offer the proposals the user rejected in the stress test as candidates, and invent no others. One sentence per item, and do not encourage a long list. When nothing came up, the section says so in one line, so readers always have a place to look.

When the user rejected a proposal, also ask them to complete "Resist a change when ...", a test a later reader can apply to a concrete proposal. You may offer the reasons the user gave for their rejections as readings to confirm or correct, never a test of your own, and capture the user's wording. Skip the question when nothing was rejected.

**Capture:** the list, and the resist line when there is one.
