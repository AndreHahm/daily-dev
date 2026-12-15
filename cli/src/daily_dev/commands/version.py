from importlib.metadata import version as package_version

import typer

from daily_dev.core.result import emit, envelope
from daily_dev.options import Json


def cli_version() -> str:
    return package_version("daily-dev")


def version(json: Json = False) -> None:
    """Show the version of daily-dev."""
    if json:
        emit(envelope(ok=True, cli={"version": cli_version()}))
    else:
        typer.echo(f"daily-dev {cli_version()}")
