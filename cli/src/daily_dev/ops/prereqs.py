"""Prerequisites (I18): report missing tools, and install the agent-browser companion skill when chosen."""

import os
import shutil
import subprocess
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.editions import Edition
from daily_dev.core.result import Action
from daily_dev.core.target import config_override
from daily_dev.ops import gitignore
from daily_dev.ops.base import Context, StepFailed, Workspace

AGENT_BROWSER = ["npx", "skills", "add", "https://github.com/vercel-labs/agent-browser", "--skill", "agent-browser"]
UV_INSTALLER = "curl -LsSf https://astral.sh/uv/install.sh | sh"


def missing(editions: list[Edition]) -> list[str]:
    """One warning per missing tool, with how to get it."""
    out = []
    if shutil.which("jq") is None:
        out.append("jq is missing; the hooks and the status line need it (brew install jq, or sudo apt install jq)")
    if shutil.which("gh") is None:
        out.append("gh is missing; many skills need it: install it from https://cli.github.com/, then gh auth login")
    elif subprocess.run(["gh", "auth", "status"], capture_output=True, check=False).returncode != 0:  # noqa: S607
        out.append("gh is not signed in; run gh auth login")
    if shutil.which("uv") is None:
        out.append(
            f"uv is missing, so daily-dev cannot reinstall itself from the clone; install it with {UV_INSTALLER}"
        )
    for edition in editions:
        if edition.peer and shutil.which(edition.peer[0]) is None:
            out.append(f"{edition.peer[0]} is missing; peer review in {edition.title} needs it: {edition.peer[1]}")
    return out


def _present(ctx: Context) -> bool:
    """Whether the companion is in the skills folder the harness reads, where ``skills add`` puts it."""
    return (ctx.target.skills / "agent-browser").exists()


def companion(ctx: Context) -> None:
    if not ctx.edition.companion or ctx.answer("agentBrowser") != "install" or _present(ctx):
        return
    root = ctx.target.root
    flag = "-p" if root is not None else "-g"
    command = [*AGENT_BROWSER, "--agent", "claude-code", "-y", flag]
    cwd = root or ctx.home
    ctx.ws.change(ctx.target.skills / "agent-browser", "", Action.added, " ".join(command))
    keep_out = root is not None and ctx.answer("skillsTracked") != "commit"

    def install() -> None:
        before = _untracked(root) if keep_out and root else set()
        if shutil.which("npx") is None:
            msg = "npx is missing, so agent-browser could not be installed; install Node.js and run install again"
            raise StepFailed(msg)
        # skills 1.11.0 writes a global Claude Code skill to $CLAUDE_CONFIG_DIR/skills, joining a relative value to
        # its own working directory, so it gets the folder this install resolved, as an absolute path.
        override = config_override(ctx.edition)
        env = {**os.environ, ctx.edition.config_env: str(override)} if override is not None else None
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, check=False)  # noqa: S603
        if result.returncode != 0:
            msg = f"installing agent-browser failed: {result.stderr.strip() or result.stdout.strip()}"
            raise StepFailed(msg)
        if keep_out and root and ctx.target.exclude is not None:
            created = sorted(_untracked(root) - before)
            if created:
                ws = Workspace(ctx.home)
                gitignore.append_lines(ws, ctx.target.exclude, exclude_lines(created), root=None)
                ws.apply()
                ctx.ws.changes.extend(ws.changes)

    ctx.ws.act(install)


def _untracked(root: Path) -> set[str]:
    """Every untracked file, one by one, so a new file inside an untracked folder still shows."""
    out = gitops.git(["status", "--porcelain", "--untracked-files=all"], root)
    return {line[3:] for line in out.splitlines() if line.startswith("??")}


def exclude_lines(created: list[str]) -> list[str]:
    """Exclude lines for new files: the companion's skill folder as one line, any other file by itself."""
    lines = []
    for path in created:
        parts = path.split("/")
        if "agent-browser" in parts[:-1]:
            line = "/" + "/".join(parts[: parts.index("agent-browser") + 1]) + "/"
        else:
            line = "/" + path
        if line not in lines:
            lines.append(line)
    return lines
