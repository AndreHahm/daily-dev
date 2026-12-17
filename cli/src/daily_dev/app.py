import sys
import traceback
from collections.abc import Sequence
from typing import Annotated, Any

import typer
from typer.core import TyperGroup

from daily_dev.commands.config import config_app
from daily_dev.commands.contribute import contribute_app
from daily_dev.commands.doctor import doctor
from daily_dev.commands.help import help_command
from daily_dev.commands.init import init
from daily_dev.commands.install import install
from daily_dev.commands.repair import repair
from daily_dev.commands.status import status
from daily_dev.commands.uninstall import uninstall
from daily_dev.commands.update import update
from daily_dev.commands.upstream import upstream_app
from daily_dev.commands.version import cli_version, version
from daily_dev.core.result import emit, envelope, scrub

EXIT_USAGE = 2
EXIT_INTERRUPTED = 130  # The shell convention for SIGINT, which typer also uses.


def _options(args: Sequence[str]) -> list[str]:
    """The arguments before any ``--`` separator.

    A value that is literally ``--json`` or ``--help`` counts as the flag; no command takes such a value.
    """
    args = list(args)
    return args[: args.index("--")] if "--" in args else args


def _failure(code: str, message: str, exit_code: int) -> None:
    emit(envelope(ok=False, problems=[{"code": code, "message": message}]))
    sys.exit(exit_code)


class DailyDevGroup(TyperGroup):
    """The root group; under ``--json`` it reports every failure as the JSON envelope."""

    def invoke(self, ctx: Any) -> None:
        # Discard command return values, so the exit code is 0 or an explicit typer.Exit in both modes.
        super().invoke(ctx)

    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        argv = list(sys.argv[1:] if args is None else args)
        options = _options(argv)
        if not (standalone_mode and "--json" in options):
            # Pass the original args, so typer still expands wildcards on Windows.
            return super().main(args, prog_name, complete_var, standalone_mode, windows_expand_args, **extra)
        if "--help" in options:
            # A JSON caller gets the help as data: `X --json --help` runs `help X --json`.
            path = list(options[: next((i for i, a in enumerate(options) if a.startswith("-")), len(options))])
            argv = ["help", *path, "--json"]
        try:
            code = super().main(argv, prog_name, complete_var, False, windows_expand_args, **extra)
        except typer.TyperException as error:
            _failure("usage" if error.exit_code == EXIT_USAGE else "error", error.format_message(), error.exit_code)
        except typer.Abort:
            _failure("aborted", "Aborted.", 1)
        except Exception as error:  # noqa: BLE001 - every failure under --json must reach the caller as JSON
            typer.echo(scrub(traceback.format_exc()), err=True, nl=False)
            _failure("internal", f"{type(error).__name__}: {error}", 1)
        if code == EXIT_INTERRUPTED:
            _failure("interrupted", "Interrupted.", EXIT_INTERRUPTED)
        # Outside standalone mode, typer returns the code of an explicit exit, and None otherwise.
        sys.exit(code or 0)


app = typer.Typer(
    cls=DailyDevGroup,
    no_args_is_help=True,
    rich_markup_mode="rich",
    help="Install, update, configure, check, repair, and uninstall Daily-Dev.",
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"daily-dev {cli_version()}")
        raise typer.Exit


@app.callback()
def root(
    _version: Annotated[
        bool,
        typer.Option("--version", "-V", callback=_print_version, is_eager=True, help="Show the version and exit."),
    ] = False,
) -> None:
    """Install, update, configure, check, repair, and uninstall Daily-Dev."""


app.command("install")(install)
app.command("init")(init)
app.command("uninstall")(uninstall)
app.command("update")(update)
app.command("doctor")(doctor)
app.command("repair")(repair)
app.command("status")(status)
app.add_typer(config_app, name="config")
app.add_typer(upstream_app, name="upstream")
app.add_typer(contribute_app, name="contribute")
app.command("help")(help_command)
app.command("version")(version)


def main() -> None:
    app(prog_name="daily-dev")
