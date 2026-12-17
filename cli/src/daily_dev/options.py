"""Option definitions shared by the commands.

Each command attaches only the options that mean something for it.
"""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from daily_dev.core.editions import Scope


class Edition(StrEnum):
    claude = "claude"
    codex = "codex"
    all = "all"


Json = Annotated[bool, typer.Option("--json", help="Print one JSON object instead of text.")]
EditionOption = Annotated[Edition | None, typer.Option("--edition", help="The edition to act on.")]
ScopeOption = Annotated[Scope | None, typer.Option("--scope", help="The install scope to act on.")]
Root = Annotated[
    Path | None,
    typer.Option("--root", help="The repository root of a Repository-scope install.", file_okay=False),
]
RepositoryRoot = Annotated[
    Path | None,
    typer.Option(
        "--root", help="The repository whose settings to read or change (default: the current one).", file_okay=False
    ),
]


class Layer(StrEnum):
    local = "local"
    team = "team"
    user = "user"


LayerOption = Annotated[Layer, typer.Option("--layer", help="The settings layer to write.", show_default=False)]
Yes = Annotated[bool, typer.Option("--yes", help="Answer every question with its recommended option.")]
Answers = Annotated[
    Path | None,
    typer.Option("--answers", help="A JSON file that maps question ids to answers.", dir_okay=False),
]
ConfirmUserAnswers = Annotated[
    bool,
    typer.Option(
        "--confirm-user-answers",
        help="Let the answers file answer questions only the user may answer; pass it only for answers the user gave.",
    ),
]
DryRun = Annotated[bool, typer.Option("--dry-run", help="Report the changes without writing them.")]
Reconfigure = Annotated[
    bool,
    typer.Option(
        "--reconfigure",
        help="Ask the recorded feature choices again, then add what is newly on and remove what is now off.",
    ),
]
Self = Annotated[
    bool, typer.Option("--self", help="Also uninstall the daily-dev command itself (uv tool uninstall daily-dev).")
]
All = Annotated[
    bool, typer.Option("--all", help="Remove every recorded install, after one confirmation of the full list.")
]
To = Annotated[
    str | None,
    typer.Option(
        "--to",
        metavar="REF",
        help="Update to this commit id, vX.Y.Z tag, or ref name instead of the latest release.",
        show_default=False,
    ),
]
Restart = Annotated[
    bool, typer.Option("--restart", help="Drop the update planned before and plan it again from a fresh fetch.")
]
Continue = Annotated[
    bool,
    typer.Option(
        "--continue", help="Resume the update a reinstalled daily-dev handed over; it never reinstalls again."
    ),
]
FinishMerges = Annotated[
    bool,
    typer.Option(
        "--finish-merges", help="Install the merged skills the update prepared, once their results are ready."
    ),
]
AllowSelfUpdate = Annotated[
    bool,
    typer.Option(
        "--allow-self-update",
        help="Approve reinstalling daily-dev from the new head, a question --yes does not answer.",
    ),
]
