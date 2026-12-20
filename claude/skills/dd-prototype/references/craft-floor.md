# Craft Floor

Read this for a question settled by seeing. A variant judged through a broken render is a false negative: text the user cannot read, a control with no visible focus, or copy that overflows gets read as "that direction is worse" when the direction was never the problem. Apply only the items the question puts in play; a placement question gains no loading state from this list.

## The Floor

- **Contrast:** body text at 4.5:1 against its background, large text (about 24px, or 19px bold) at 3:1, and controls, focus rings, and graphics that carry meaning at 3:1.
- **Measure:** body text at 65 to 75 characters a line.
- **Spacing:** one rhythm across the surface; related things grouped tightly and unrelated ones apart, with a heading closer to the text it introduces than to the block above it.
- **Type scale:** steps obvious at a glance in size or weight.
- **States:** the states the surface really has (hover, focus, disabled, loading, error, empty), shown with real content at the shortest and longest values the product plausibly holds.
- **Keyboard focus:** visible on every interactive element.
- **Motion:** at most one authored moment, with content legible without it.
- **Copy:** controls name the action they perform, and errors say what went wrong and what to do next.

## Specificity

A surface can clear every item above and still be a template, the arrangement any product would get. Rework these tells rather than soften them: a full-width opening block with a centered headline, a subhead, and two buttons; a row of equal cards, each an icon in a circle above a heading and a line of text; a gradient behind headline text; small uppercase letter-spaced labels above every section; one corner radius on every surface whatever the surface is; a numbered sequence over things that are not a sequence. Test: with the product's name and copy removed, could a reader tell which product this is? If not, the direction is not decided yet.

Check the rendered result, not the stylesheet: a rule that should produce 4.5:1 and a screen that does are different claims.
