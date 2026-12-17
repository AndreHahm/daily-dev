"""The local Daily-Dev clone, ``~/.daily-dev/repo`` (I1)."""

from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Action, Refused
from daily_dev.ops.base import Workspace

UPSTREAM = "https://github.com/AndreHahm/daily-dev.git"
GITHUB_USER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"


def path(home: Path) -> Path:
    return home / ".daily-dev" / "repo"


def fork_url(user: str) -> str:
    return f"https://github.com/{user}/daily-dev.git"


def check(home: Path) -> bool:
    """Whether the clone exists; refuse a folder there that is not a git checkout."""
    repo = path(home)
    if not repo.exists():
        return False
    if gitops.try_git(["rev-parse", "--git-dir"], repo) is None:
        msg = f"{repo} exists but is not a git repository; move it aside and run install again"
        raise Refused(msg)
    return True


def installed_here(home: Path) -> bool:
    """Whether Daily-Dev is on this machine: the clone exists and ``~/.daily-dev/config.json`` does too."""
    return check(home) and (home / ".daily-dev" / "config.json").is_file()


def plan(ws: Workspace, mode: str, user: str | None) -> None:
    """Stage cloning the repository; a fork also gets the upstream remote."""
    repo = path(ws.home)
    url = fork_url(user) if mode == "fork" and user else UPSTREAM
    ws.change(repo, "", Action.added, url)

    def clone() -> None:
        repo.parent.mkdir(parents=True, exist_ok=True)
        gitops.git(["clone", "--quiet", "--", url, str(repo)], repo.parent)
        if mode == "fork":
            gitops.git(["remote", "add", "upstream", UPSTREAM], repo)

    ws.act(clone)


def skill_names(clone: Path, edition: str) -> list[str]:
    folder = clone / edition / "skills"
    return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
