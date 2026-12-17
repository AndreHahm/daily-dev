"""``daily-dev status``: the installs that apply here, each green, yellow, or red, the version, and the clone.

It runs doctor's checks for those installs and changes nothing. Red is a problem doctor reports for the install
whose fix is repair's, automatic or asked, or the user's. Yellow is no such problem, but the install is not at the
newest trusted release, a problem's fix is ``daily-dev update``, or the committed files were updated elsewhere.
Green is everything else. A record that does not validate is red too. A problem doctor names no install for counts
for the installs of the edition it concerns (a peer-review CLI, a record collision) or, when it is shared (the clone
and its remote, the resolver's user copy, a setting, the repository's ``.daily-dev/``), for every install here. The
text line and each install's ``reasons`` in ``--json`` name the finding ids behind a red or yellow install
(``record.invalid`` and ``release.behind`` where no finding says it); a green install has none.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from daily_dev.commands.doctor import Online
from daily_dev.commands.uninstall import label
from daily_dev.commands.version import cli_version
from daily_dev.core import gitops, records, target
from daily_dev.core.editions import EDITIONS
from daily_dev.core.files import read_json
from daily_dev.core.result import Report, run
from daily_dev.core.target import InstallTarget
from daily_dev.doctor.checks import PROBLEM, Doctor, Finding, Fix, standing
from daily_dev.ops import clone, missing
from daily_dev.ops.base import Context, Workspace
from daily_dev.options import Json
from daily_dev.update import plan

GREEN, YELLOW, RED = "green", "yellow", "red"
REPAIRED = (Fix.auto, Fix.consent, Fix.user)
YELLOW_NOTES = ("update.release", "update.elsewhere")
INVALID = "record.invalid"  # the install's record does not validate
BEHIND = "release.behind"  # not at the newest trusted release, with no update.release note to say so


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


def color(findings: list[Finding], t: InstallTarget, *, current: bool, valid: bool = True) -> tuple[str, list[str]]:
    """The install's color and why: doctor's findings for it, whether it is at or past the newest trusted release,
    and whether its record validates."""
    install = label(t)
    mine = [f for f in findings if f.install == install or (f.install is None and f.edition in (None, t.edition.name))]
    problems = [f for f in mine if f.severity == PROBLEM]
    red = ([] if valid else [INVALID]) + [f.id for f in problems if f.fix in REPAIRED]
    if red:
        return RED, list(dict.fromkeys(red))
    yellow = [f.id for f in problems if f.fix is Fix.update]
    yellow += [f.id for f in mine if f.id in YELLOW_NOTES and f.install == install]
    if not current and "update.release" not in yellow:
        yellow.append(BEHIND)
    return (YELLOW, list(dict.fromkeys(yellow))) if yellow else (GREEN, [])


def _standing(t: InstallTarget, repo: Path, mode: str) -> tuple[dict[str, Any], str, bool]:
    """The install's ``ref`` and ``version``, the words the text line shows for them, and whether it is current.

    A link-mode install follows the clone, so its ``ref`` is the clone's HEAD and it is never behind a release. A
    record without a ``ref``, or with one the clone lacks, counts as behind the newest release when one is known.
    """
    ctx = Context(Workspace(t.home, dry_run=True), t, repo, {}, mode, plan.prefix(t))
    try:
        linked = missing.linked(ctx)
        ref = missing.recorded_ref(ctx)
    except (OSError, ValueError):
        linked, ref = False, None
    have = repo.is_dir() and gitops.toplevel(repo) is not None
    if linked and have:
        ref = gitops.try_git(["rev-parse", "--verify", "HEAD^{commit}"], repo) or ref
    at = standing(repo, ref, missing.trusted(repo, mode) if have else [])
    version = at.release.version if at.release is not None else None
    if linked:
        shown = "linked"
    elif version is not None:
        shown = f"release {version}"
    elif at.ahead:
        shown = "ahead of the latest release"
    elif ref is not None:
        shown = f"ref {ref[:12]}"
    else:
        shown = "no ref recorded"
    return {"ref": ref, "version": version}, shown, linked or at.current


def _line(found: dict[str, Any], shown: str | None, state: str | None, why: Sequence[str] = ()) -> str:
    edition = EDITIONS[found["edition"]].title
    scope = "User scope" if found["root"] is None else f"Repository scope in {found['root']}"
    if not state:
        return f"{edition}: {scope}, not checked"
    reasons = f" ({', '.join(why)}; daily-dev doctor shows each)" if why else ""
    return f"{edition}: {scope}, {shown}, {state}{reasons}"


def status_report(*, online: bool, as_json: bool, home: Path | None = None, cwd: Path | None = None) -> Report:
    home = home or Path.home()
    data, warnings = where(home, cwd)
    report = Report(warnings=warnings)
    installs: dict[str, Any] = data["installs"]
    repo = clone.path(home)
    mode = data["clone"]["repoMode"] or "clone"
    checked: list[InstallTarget] = []
    findings: list[Finding] = []
    if any(installs.values()):
        try:
            doc = Doctor(home, cwd or Path.cwd(), online=online, command="status")
            findings = doc.run()
            checked = doc.checked
        except Exception as error:  # noqa: BLE001 - status reports the installs even when the checks cannot run
            report.warn(f"cannot check the installs: {type(error).__name__}: {error}")
        report.warn(*(f.message for f in findings if f.id == "releases.fetch"))
    lines = []
    for name, found in installs.items():
        if found is None:
            lines.append(f"{EDITIONS[name].title}: not installed here")
            continue
        t = next((c for c in checked if c.edition.name == name and str(c.record) == found["record"]), None)
        if t is None:
            installs[name] = {**found, "ref": None, "version": None, "state": None, "reasons": []}
            lines.append(_line(found, None, None))
            continue
        valid = True
        try:
            records.load(t.record)
        except ValidationError as error:
            valid = False
            report.warn(f"the install record {t.record} does not validate: {error.error_count()} problem(s)")
        except (OSError, ValueError):
            pass  # where() names a record it cannot read
        fields, shown, current = _standing(t, repo, mode)
        state, why = color(findings, t, current=current, valid=valid)
        installs[name] = {**found, **fields, "state": state, "reasons": why}
        lines.append(_line(found, shown, state, why))
    report.data.update(data, cli={"version": cli_version()})
    if not as_json:
        mode_line = data["clone"]["repoMode"] or "not recorded"
        clone_line = f"{repo}, mode {mode_line}" if data["clone"]["exists"] else f"{repo} does not exist"
        report.data["notes"] = [*lines, f"daily-dev {cli_version()}", f"clone: {clone_line}"]
    return report


def status(online: Online = False, json: Json = False) -> None:
    """Show the installs that apply here (green, yellow, or red), the version, and the clone; changes nothing."""
    run(lambda: status_report(online=online, as_json=json), as_json=json)
