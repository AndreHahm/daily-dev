from typing import Annotated, Any

import typer
from typer.core import TyperGroup

from daily_dev.core.result import emit, envelope
from daily_dev.options import Json

CommandPath = Annotated[list[str] | None, typer.Argument(help="The command to show help for.", show_default=False)]


def help_command(ctx: typer.Context, command: CommandPath = None, json: Json = False) -> None:
    """Show the help of daily-dev or of one of its commands."""
    current = ctx.find_root()
    cmd = current.command
    for name in command or []:
        sub = cmd.get_command(current, name) if isinstance(cmd, TyperGroup) else None
        if sub is None:
            # Click's own wording, so this matches the usage error for an unknown command.
            message = f"No such command '{name}'."
            if json:
                emit(envelope(ok=False, problems=[{"code": "usage", "message": message}]))
            else:
                typer.echo(message, err=True)
            raise typer.Exit(2)
        current = sub.make_context(name, [], parent=current, resilient_parsing=True)
        cmd = sub
    if json:
        emit(envelope(ok=True, help=_describe(cmd, current)))
        return
    # Typer's rich formatter prints the help itself and returns an empty string.
    text = cmd.get_help(current)
    if text:
        typer.echo(text)


def _parameter(param: Any) -> dict[str, Any]:
    return {
        "required": bool(param.required),
        "multiple": bool(param.multiple) or param.nargs != 1,
        "help": getattr(param, "help", None) or "",
    }


def _describe(cmd: Any, ctx: Any) -> dict[str, Any]:
    """Describe a command as data, for callers that read ``--json``."""
    params = [param for param in cmd.get_params(ctx) if not getattr(param, "hidden", False)]
    options = [
        {"names": [*param.opts, *param.secondary_opts], "flag": bool(param.is_flag), **_parameter(param)}
        for param in params
        if param.param_type_name == "option"
    ]
    arguments = [{"name": param.name, **_parameter(param)} for param in params if param.param_type_name == "argument"]
    commands = []
    if isinstance(cmd, TyperGroup):
        for name in cmd.list_commands(ctx):
            sub = cmd.get_command(ctx, name)
            if sub is not None and not sub.hidden:
                commands.append({"name": name, "summary": sub.get_short_help_str(limit=200)})
    return {
        "command": ctx.command_path,
        "summary": cmd.get_short_help_str(limit=200),
        "arguments": arguments,
        "options": options,
        "commands": commands,
    }
