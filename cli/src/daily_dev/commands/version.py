from importlib.metadata import version as package_version

import typer

from daily_dev.core.result import emit, envelope
from daily_dev.options import Json

# A skill from before status reads a version --json without installs as "not installed" unless a warning says why.
MOVED = "the installs and the clone are no longer here; run daily-dev status --json"


def cli_version() -> str:
    return package_version("daily-dev")


def version(json: Json = False) -> None:
    """Show the version of daily-dev."""
    if json:
        payload = envelope(ok=True, cli={"version": cli_version()})
        payload["warnings"] = [MOVED]
        emit(payload)
    else:
        typer.echo(f"daily-dev {cli_version()}")
