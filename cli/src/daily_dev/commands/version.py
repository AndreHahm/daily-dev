from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

import typer

from daily_dev.core import target
from daily_dev.core.editions import EDITIONS
from daily_dev.core.files import read_json
from daily_dev.core.result import emit, envelope, scrub
from daily_dev.ops import clone
from daily_dev.options import Json


def cli_version() -> str:
    return package_version("daily-dev")


def _repo_mode(home: Path) -> str | None:
    try:
        mode = (read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode")
    except (OSError, ValueError):
        return None
    return mode if isinstance(mode, str) else None


def where(home: Path | None = None, cwd: Path | None = None) -> tuple[dict[str, Any], list[str]]:
    """The install of each edition that applies in ``cwd`` (or null), the clone, and warnings; reads only.

    An unreadable record or working folder makes that install null with a warning, so the command still succeeds.
    """
    home = home or Path.home()
    warnings: list[str] = []
    try:
        here = cwd or Path.cwd()
    except OSError as error:
        here = None
        warnings.append(f"cannot read the current folder: {error}")
    # Install discovery reads a malformed record as empty, so name each one here rather than report no install.
    dd = home / ".daily-dev"
    try:
        records = [dd / "config.json", *sorted((dd / "projects").glob("*.json"))]
    except OSError as error:
        records = [dd / "config.json"]
        warnings.append(f"cannot list the install records: {error}")
    for record in records:
        try:
            read_json(record)
        except (OSError, ValueError) as error:
            warnings.append(f"cannot read the install record {record}: {error}")
    installs: dict[str, Any] = {}
    for name, edition in EDITIONS.items():
        try:
            found = target.active(edition, here, home=home) if here is not None else None
        except (OSError, ValueError) as error:
            found = None
            warnings.append(f"cannot find the {edition.title} install: {error}")
        installs[name] = found.to_json() if found is not None else None
    repo = clone.path(home)
    data = {
        "installs": installs,
        "clone": {"path": str(repo), "exists": repo.is_dir(), "repoMode": _repo_mode(home)},
    }
    return data, warnings


def version(json: Json = False) -> None:
    """Show the version of daily-dev; --json adds the installs that apply here."""
    if json:
        data, warnings = where()
        payload = envelope(ok=True, cli={"version": cli_version()}, **data)
        payload["warnings"] = [scrub(w) for w in warnings]
        emit(payload)
    else:
        typer.echo(f"daily-dev {cli_version()}")
