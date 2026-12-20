---
name: dd-preview
description: "Stand up the project's live app and hand it to the user to try a change firsthand, then gate on their verdict before continuing. Use when the user asks to \"preview the change\", \"let me try it\", \"spin up the app so I can test it\", \"set it up so I can poke at it\", or before finalizing a UI/UX change that needs human eyes."
---

# Preview

Bring up the running app and let the user drive it themselves to judge the change, then act on their verdict.

## Step 1: Determine Scope

Resolve what to preview using the first match:

1. **User-specified** — the user says what to look at. Use that.
2. **PR** — a PR URL or number is provided. Fetch its details and read the changed code.
3. **Conversation context** — prior conversation contains recent work. Extract what changed, where it lives, and the expected behavior.
4. **App-level discovery** — fresh context with no prior work. Examine entry points, routes, and the README to identify the app's core user-facing flows.

If the resolved scope has no user-visible surface to try (a CLI-only change, a library with no entry point, backend work with no UI to look at), present this message: "Nothing to preview — <one-line reason>." Then update or check the active plan and proceed to any remaining task.

## Step 2: Determine Launch Approach

Check for a project-specific skill or plugin that launches the app, and use it if present. Otherwise use the fallback for the surface type:

- **Web app** → start the dev server; the access point is the local URL and port
- **Desktop/native app** → build and launch the app so its window is open

## Step 3: Bring Up the Stack

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.devServer commands.devServerPort` from the repository root, using `commands.devServer` (default unset) and `commands.devServerPort` (default unset). A set `commands.devServer` is the command that starts the server the user opens, run as written, and a set `commands.devServerPort` is its port; find any that is unset as below. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Before starting any server, find the port each one will bind (for the server the user opens, `commands.devServerPort` when it is set; otherwise from the project's dev script, framework config, or environment, or the framework's default when none is set) and check whether it is taken (`lsof -i :<port>` or `ss -ltnp`). In the Linux sandbox these see only the processes of their own call, and `ss` cannot open its netlink socket, so an empty answer there does not mean the port is free: also probe `http://localhost:<port>` with `curl -s -m 2 -o /dev/null`, and treat any answer as a holder whose owner is not visible. Reuse a running process only when it serves this working tree's current code: it runs from this checkout's directory and reloads on change, or it started after the change. Its command line, working directory, or a container's compose project directory is the usual evidence. Otherwise output what holds the port (PID, command, and working directory, or only the port when its owner is not visible), then use `request_user_input` with **Use another port** (Recommended), **Stop that process**, and **Stop here**. Never kill the holder or start past it without asking, and a server that would move to another port on its own counts as starting past it. On **Stop here**, nothing has started yet, so update or check the active plan and proceed to any remaining task.

Start backend services and frontend together — a frontend-only change still needs the backend running to be exercised. Build first if the project requires a build step.

Start each long-running process in the foreground of its own shell call; while it still runs when the call returns, it continues as a session to poll, so poll it until it reports ready. Never detach it with `nohup`, `&`, or `setsid`, because the sandbox can kill what a command leaves behind when the command exits. When a start fails with `Operation not permitted` on a socket, the sandbox blocks networking: stop, and tell the user that the dev server needs network access, which they can allow for the session with `-c sandbox_workspace_write.network_access=true` or by approving the command to run outside the sandbox. Keep polling those sessions for log output so backend errors and warnings surface while the user is trying the app.

If a required service cannot be stood up in this session (missing auth provider, external dependency, seed data), or a process fails to start or never reports ready, use `request_user_input` to surface the blocker and let the user choose how to proceed.

## Step 4: Point the User at the Running App

Output as text:

- The access point — the local URL and port for a web app, after confirming that the URL gets a response and that its listener (`lsof -i :<port>`) is the process you started, one of its children, or the one you chose to reuse (when the sandbox hides the listener, count it as yours when the probe's request shows up in its session's log, or when the port got no answer before the start and the server's output reports listening on it), or confirmation that the window is open for a native app
- What changed and where to look
- Any specific interaction worth checking

## Step 5: Verdict Gate

Use `request_user_input` to ask the user for their verdict after they have tried the app. Two options:

- **Looks good** — stop every process this skill started.
- **Needs changes** — note what the user wants different, make the change, rebuild or refresh the running app so it is live, then repeat this step's gate.

Then update or check the active plan and proceed to any remaining task.
