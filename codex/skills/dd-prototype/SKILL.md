---
name: dd-prototype
description: "Build throwaway static HTML prototypes so the user can try competing options for how something should work, feel, or read before it is planned or built, revise them from notes the user pins in the page, then record what they chose. Use when the user asks to \"prototype this\", \"mock up the options\", \"make a mockup\", \"wireframe this\", \"show me a few variants\", \"let me compare layouts\", \"try a few designs before we build\", or \"how should this flow feel\". Not for previewing an implemented change or for deciding what to build."
---

# Prototype

Build a throwaway prototype at the fidelity that answers the question, let the user judge it, and keep their decision for the work that follows. Do not fake the dimension being tested: a question about how a flow or control behaves is settled by driving it, so a screen that only looks right does not answer it; a question about how a layout or palette reads is settled by seeing it at real finish, so a thin sketch does not answer it either. The user's judgment of the artifact settles the question, never yours.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

If you are a sub-agent, stop before starting a plan (a sub-agent may have no way to reach the user through `request_user_input`; this is not verified for current Codex): report that prototyping needs a person to try the options, then update or check the active plan and proceed to any remaining task.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Scope the question
2. Build the prototype
3. Check the render and hand it over
4. Collect notes in the page
5. Record the verdict
6. Apply or recap

## Step 1: Scope the Question

Take the question from the request, a plan or spec passed in, or the conversation. Before building you need the product surface, the question, and any hard constraints (what must stay, what must not change). Ask for a missing surface or constraint; do not ask the user to answer the question itself in chat.

Read only what the question touches: the page, component, or flow to recreate, its files, what it does today, and its constraints. Do not scan the whole tree.

Classify the question two ways:

- **Seeing or driving:** settled by seeing when the judgment lands on the rendered result (how a layout reads, what a palette does, how dense a screen feels); settled by driving when it lands on what happens as the user moves through it (a flow, a state model, how a control answers).
- **Narrow or wide:** narrow is a specific detail with a small set of close options (this control or that, this placement); build two or three close variants. Wide is an open space (how could this work); name three to five distinct approaches first, each in one plain line stating its organizing principle (what the user does or sees first, what the surface behaves like), and ask the user free-form which of them to build, naming the ones you recommend first. Two approaches whose lines say the same thing are one approach, and a palette or typeface swap over one arrangement is not a separate approach. When width is unclear, ask once whether this is a close comparison or an open exploration.

When there are more options than one `request_user_input` call holds (three choices), list them all as text, offer the recommended ones as choices, and let the user name any other through "Other". Step 5 follows the same rule.

When there are several questions, start with the one that would be most expensive to get wrong, not the easiest. When what you will build (the question, the split, or the approaches) is your inference rather than the user's request, say what you will build and use `request_user_input` to get a go-ahead first.

## Step 2: Build the Prototype

Build under `<artifacts>/prototypes/<YYYY-MM-DD>-<slug>/`, with one child directory per question (`01-<question>/`, `02-<question>/`). Write static, self-contained HTML, CSS, and SVG that open from the file system; recreate what the question needs from the current product rather than standing up the app, and leave the product's own files untouched, except in an overlay run. Default to the web even for a non-web product, unless the user names a technology or the dimension cannot be shown in a browser without faking it; then build in the medium the dimension needs and say so first. When the dimension is photographic or painterly and this session has no image generation, say that the capability is missing instead of substituting markup that fakes it; where markup can carry the dimension honestly, use it and say so.

Throwaway means unmaintained, not thin. A driving question gets enough interaction to drive the flow or state model; a seeing question gets the finish needed to judge it. Where the product already has a visual language, keep it for everything except the dimension being judged, so the variants differ only in what the question is about. For a seeing question, read [references/craft-floor.md](references/craft-floor.md), and when the dimension is a visual direction, also run the `$dd-frontend-design` skill for it; where the two disagree, the craft floor's limits win.

Put the options on one comparison page so they can be judged together, unless that would distort what is judged: a scroll or a transition gets a full-size page of its own. Label each option with its name and, for a wide question, its one-line principle. When a control swaps the options in place, such as tabs, give each option's container `data-dd-variant="<name>"` with a name no other option on the page uses, so a note pinned in the page stays with its option.

**Overlay run.** When the user asks for it, or the question is density or chrome on an existing page that an isolated copy would hide, build the options as a throwaway overlay inside the real app instead. Before changing a product file, copy it to `.daily-dev/prototype-overlay/<run>/` under its repository path; a file that already had uncommitted changes is copied with them. Keep `.daily-dev/prototype-overlay/<run>/manifest.json` current: each copied path, each path the overlay creates, and for each one the SHA-256 of the overlay's own last write to it, updated after every overlay write. Never commit or stage overlay edits. The user judges it in the running app: reuse a dev server only when it serves this checkout's current code, and when another process holds its port, leave that process running and ask the user rather than moving to another port. An overlay run skips Step 4, and Step 6 restores the files and stops a dev server this skill started.

## Step 3: Check the Render and Hand It Over

Check that the dimension being judged works as rendered before handing anything over. Open each page with a browser tool when one is available: for a seeing question, check every variant at rest against the craft floor; for a driving question, drive each variant's flow once. A file that exists is not a screen that works. Also check every page for template tells, which make an option read as unfinished and pull the judgment off the question: leftover boilerplate, placeholder text (lorem ipsum, TODO, sample names the product would never show), and default titles such as an untitled page or a framework's default `<title>`. Replace them with content from the product. When you cannot check the render, say so.

For an isolated web prototype, offer the in-page review when `node --version` reports 18 or later: use `request_user_input` with **Pin notes in the page (Recommended)**, where the user marks up the page and you revise it while it reloads, and **Review in chat**. When the user takes it, read [references/annotation-loop.md](references/annotation-loop.md) and start its helper. Otherwise open pages from the file system, and only when a page cannot run from `file://` (it loads modules or fetches files), start the same helper without `--annotate`, as that file describes; it serves on a fixed loopback port and checks who holds it. Keep the `pid` it prints for Step 6.

Then give the user the path or URL, what each option is, and what to try.

## Step 4: Collect Notes in the Page

Skip this step, marking it completed, when the user chose chat, the run is an overlay or not on the web, or the helper could not start (say why in one line).

Run the wait from [references/annotation-loop.md](references/annotation-loop.md) in the foreground and stay on it: when the shell hands back a wait that is still running, keep waiting on that same session for the longest time allowed, and when the wait was killed, run it again (notes stay queued). Do not poll it on a short timer, and do not end the turn while it runs. Apply each batch as that file says, then start the next wait. When the loop ends, stop the helper as that file says and continue to Step 5.

## Step 5: Record the Verdict

Use `request_user_input` to ask which option wins, with the options as choices plus **Adjust one first**, following the overflow rule from Step 1. On an adjustment, revise that screen in place, check it again as in Step 3, and ask again.

Record each question's outcome in `decisions.md` in the run directory: the question, what was built and where (for an overlay run, the files it changed and that they were restored), and either the winner with why, what was rejected, and the adjustments the user stated, or how the question was reframed. A reframing is never written as a winner. Note whether the user picked the winner themselves or left the pick to you.

Then work out which questions are still worth building for: a decision can answer a later question, make one pointless, or raise a new one. When a related question still needs an artifact, set Steps 2 to 5 back to `pending` with `update_plan` and return to Step 2 for it. When the decision changed what the user wants to build rather than answering the question, stop building and carry what was learned to Step 6.

## Step 6: Apply or Recap

When a plan or spec was passed in or named in this session as the one this prototype serves, record each decision in it, in its own style. Mark a plan decision *Settled by the user* only when the user picked the winner themselves from the built options; a pick left to you is not settled. When a decision contradicts something the plan or spec already records, show both and ask the user before editing. When a decision changes what a plan step requires (its scope, files, or acceptance criteria), mark that step as needing replanning, naming the decision, instead of leaving it as written, so whoever runs the plan does not build the stale version. Otherwise do not create a plan: recap the decisions from `decisions.md` with the prototype path, and suggest the `$dd-planning` skill as the next step.

Stop any server this skill started, and confirm that its `pid` is gone. After an overlay run, hash each file in the manifest before touching it. When its hash differs from the manifest's, something other than the overlay changed it since its last write: show its diff against the saved copy (for a created file, its contents) and use `request_user_input` to ask whether to restore or delete it anyway or leave it as is; when `request_user_input` is not available, leave it as is and name it. Put each other copied file back from `.daily-dev/prototype-overlay/<run>/`, delete the other files the overlay created, and check with `git status` and a comparison against each copy that the product tree is as it was; touch nothing else, never work you did not make. Name any file you could not restore. Never delete the run directory; it is the user's to prune.

Then update or check the active plan and proceed to any remaining task.
