"""The JSON envelope every command prints under ``--json``."""

import json
from typing import Any

import typer


def envelope(*, ok: bool, problems: list[dict[str, str]] | None = None, **data: Any) -> dict[str, Any]:
    """Return the envelope, with command-specific fields after the common ones."""
    return {"ok": ok, "changes": [], "questions": [], "warnings": [], "problems": problems or [], **data}


def emit(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, indent=2))
