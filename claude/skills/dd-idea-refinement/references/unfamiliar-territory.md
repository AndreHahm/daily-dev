# Unfamiliar Territory

Two aids for a user working outside what they know. The vocabulary lens gives them the field's names for what they describe. The decision map lays out the decisions they will face in territory they cannot evaluate, so they choose among options instead of guessing.

## Vocabulary Lens

A user outside their field describes what they want by what it should do, because they do not know what the field calls it. Built from that description, the work starts from scratch, and the user never learns that the field has names, techniques, and working systems for exactly this.

**When it runs.** The opening request describes the thing in everyday or roundabout words, and the field it belongs to has established terms the request never uses. It does not run when the request or the project's docs already use those terms, when the request is a familiar change to something the project already does, or when you cannot tell whether the gap is there.

**What it shows.** Show it before the first question. It asks nothing and proposes nothing. List only the terms that would change what gets built, ranked by how much; one is enough when only one would. For each term:

- the term, and its plain meaning in one sentence
- the words of the request it names, quoted
- what knowing it lets the user ask for, written as a request they could now make
- one real project, paper, or system that uses it, with its link, only when the link was confirmed as below

Add two or three adjacent fields that solved the same problem under other names, only when that many really exist: the field and its name for the problem, what carries over, and where the analogy breaks.

**Links.** Cite only a link you opened in this run, by loading the page itself and checking that it is the project, paper, or system you named; a search result that lists the page does not count. When a link does not open or shows something else, drop that example without comment, or replace it with one you can confirm. When none can be confirmed, the term stands without an example. When no web tool is reachable, cite nothing and say once that the examples could not be checked.

A term the user says is not what they mean is dropped. When the project already names the concept under its own label, show both names and use the project's label from then on.

## Decision Map

**When to offer it.** Offer the map when the user says they do not know the area ("I know nothing about this", "I've never touched that module", "I don't know what to ask"), or when two answers in a row show they cannot evaluate the question at all ("I don't know", "you decide" to a question that needs knowledge of the area). A user who understands the options but has not picked one is undecided, not unfamiliar: keep interviewing. When the signal is unclear, keep interviewing.

The offer covers only the unfamiliar territory. Questions about the user's own problem, users, and priorities continue as usual, since the user is the authority on those. Offer it once per territory, at the first signal, and never switch into it without asking. When the user declines, or no user can answer, do not offer it again: take the recommended defaults and record each as an assumption.

**Ground it first.** For territory inside the repository, read the code before mapping it; do not map it from model knowledge alone. For territory outside it, research with the web tools that are reachable. When none are, model knowledge is allowed, and each item that rests on it is labeled **Unverified: from model knowledge, not checked against current sources**. Look for hazards in particular: things that go wrong silently, rules the code enforces that no document states, and earlier attempts at the same job that were left half-built or reverted, with the reason they stopped.

A question the code or the sources already answer is not a decision. Show it with its answer and where the answer came from, as settled ground, never as an option menu.

**The map.** Three to seven items, in chat, each at most four lines. Do not pad: three real decisions make three items. Each item is a decision the user will face or a hazard that constrains one:

- what it is, in the user's words; a term of art the item cannot avoid is defined
- why it matters for this idea, tied to something the user said; a hazard says what it changes about the work
- for a decision only: two to four realistic options, one clause each on the trade-off that matters here, listing only options you would defend if the user picked them
- for a decision only: the recommended default, stated plainly

A hazard gets no options and no default. When it forces a choice between viable mitigations, that choice is its own decision item. Order the items by how much the answer would change the idea's shape, the highest first.

**After the map.** Ask once which items the user wants to walk through now, saying that every item left unpicked takes its recommended default as a recorded assumption. Walk through each picked decision one question at a time, with the mapped options as the choices. Record every unpicked decision's default, and every hazard's constraint, as an assumption. The map never decides anything by itself; the interview continues on informed ground.
