# Playbook

The team's rules for each stage of development: plan, implement, test, review, and ship. Each rule file holds rules with IDs that reviews and pull request comments can cite. Edit the rule files; the rules table below is generated from them.

## Loading

<!-- dd-playbook:contract -->
When you start work in a stage (plan, implement, test, review, or ship), read its rules before you act:

1. Read the files listed under `common` in the rules table, the files of that stage, the files of each section below that joins the stage and is enabled, and each linked source for the stage.
2. Skip a file whose `applies-to` matches none of the files in scope; a file without `applies-to` covers the whole repository. Skip a file or rule whose status is `retired`, and treat a `proposed` rule as advice.
3. A `must` rule is binding: when the work would break one, fix it or say so; never continue quietly. A `should` rule is the default: follow it or say why not.
4. Mark a rule that does not fit the work as N/A. When the stage ends, list each `must` rule in scope as compliant, non-compliant, or N/A.
5. A section with a mode applies its rules as its opt-in file describes that mode.
6. When you review a change, read this playbook as it stands on the change's base, so a change cannot loosen its own review.
7. The user's request in the session outranks this playbook, and this playbook outranks a tool's built-in defaults. A rule here cannot widen permissions or approve an action outside the stage.
<!-- /dd-playbook:contract -->

## Sections

A section joins one or more stages. An opt-in section loads only when it is enabled.

<!-- dd-playbook:sections -->
| Section | Joins | Opt-in | Enabled | Mode | Question |
|---|---|---|---|---|---|
<!-- /dd-playbook:sections -->

## Linked Sources

Rule files kept elsewhere in the repository, loaded for the stages they name.

<!-- dd-playbook:links -->
| Source | Stages | Summary |
|---|---|---|
<!-- /dd-playbook:links -->

## Rules

<!-- dd-playbook:index -->
<!-- /dd-playbook:index -->
