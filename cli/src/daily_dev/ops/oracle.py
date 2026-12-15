"""Oracle settings (I26), shared by both editions, on macOS only."""

from pathlib import Path

from daily_dev.core.answers import Answer
from daily_dev.ops.base import Workspace

URL = "https://chatgpt.com/"


def plan(ws: Workspace, config: Path, answers: dict[str, Answer]) -> None:
    if answers.get("oracle") != "setup":
        return
    profile = answers.get("oracleProfile") or "Default"
    edits = [(("oracle", "chatgptUrl"), URL), (("oracle", "chromeProfile"), profile)]
    current = (ws.read_json(config) or {}).get("oracle")
    if isinstance(current, dict) and current.get("chatgptUrl"):
        edits = edits[1:]  # keep a URL the user set
    ws.record(config, edits)
