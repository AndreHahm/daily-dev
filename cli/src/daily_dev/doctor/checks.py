"""Every check ``daily-dev doctor`` runs, each producing findings that ``daily-dev repair`` can act on.

A check of state an install step writes (settings, ignore rules, additions, hooks, managed rules, MCP servers, the
resolver copies, missing skills) reruns that step as a dry run with the install's recorded answers: each change
the step would make is drift, and ``repair`` runs the same step for real. So detection and repair never diverge,
and a repair touches only what install itself would write. Other checks read state directly, and their fix is
one the user consents to, one only the user can make, or ``daily-dev update``.
"""

import dataclasses
import hashlib
import json
import os
import re
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import tomlkit.exceptions

from daily_dev.core import files, gitops, records, releases, source_tree, target, tomlfile
from daily_dev.core.answers import Option, Question
from daily_dev.core.editions import EDITIONS, Edition, Scope
from daily_dev.core.releases import Release
from daily_dev.core.resolver import Resolver, ResolverError
from daily_dev.core.result import Action, Change, Refused
from daily_dev.core.target import InstallTarget
from daily_dev.ops import (
    claude_settings,
    clone,
    codex_settings,
    gitignore,
    hooks,
    instructions,
    mcp,
    missing,
    prereqs,
    presets,
    remotes,
    resolver_install,
    self_install,
    skills,
)
from daily_dev.ops.base import Context, StepFailed, Workspace, copy_tree
from daily_dev.update import apply, merge, plan, recorded, state

PROBLEM, NOTE = "problem", "note"
SAFE = (Option("skip", "Leave it"), Option("fix", "Fix it"))
# Tracked, these are a problem: handoffs and the ledger can hold secrets, and the local layer is personal.
PERSONAL = (".daily-dev/handoff", ".daily-dev/retro-ledger.jsonl", ".daily-dev/config.local.json")
VALIDATE_LINE = re.compile(r"^(?P<path>.+?): (?P<key>\S+) (?P<problem>.+)$")
GITHUB = re.compile(r"github\.com[:/]+(?P<slug>[^/]+/[^/]+?)(?:\.git)?/?$", re.IGNORECASE)


class Fix(StrEnum):
    auto = "auto"  # repair applies it without asking
    consent = "consent"  # repair asks first, a question only the user may answer
    user = "user"  # only the user can do it; the message says how
    update = "update"  # daily-dev update does it
    none = "none"  # nothing to do: a note


@dataclass
class Finding:
    id: str
    severity: str
    message: str
    fix: Fix = Fix.none
    install: str | None = None
    changes: list[Change] = field(default_factory=list)
    # The edition a finding that names no install concerns, such as its peer-review CLI; None when it is shared.
    edition: str | None = field(default=None, compare=False)
    # How repair fixes it, given the workspace to stage into; set for auto and consent fixes.
    repair: Callable[[Workspace], None] | None = field(default=None, repr=False, compare=False)
    question: Question | None = field(default=None, repr=False, compare=False)

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "severity": self.severity,
            "message": self.message,
            "fix": str(self.fix),
            "install": self.install,
        }
        if self.changes:
            out["changes"] = [change.to_json() for change in self.changes]
        if self.question is not None:
            out["question"] = self.question.id
        return out


def _describe(changes: list[Change], limit: int = 4) -> str:
    parts = [f"{c.action} {c.file}" + (f": {c.key}" if c.key else "") for c in changes[:limit]]
    more = len(changes) - limit
    return "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def _question(qid: str, text: str) -> Question:
    """A consent question: only the user may answer it, and ``--yes`` leaves the finding alone."""
    return Question(qid, text, SAFE, user_only=True, yes="skip")


def _slug(text: str) -> str:
    """A readable id part for ``text`` with a hash of the exact text, so two targets never share a question."""
    readable = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[-40:].strip("-") or "x"
    return f"{readable}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def _github_slug(url: str | None) -> str | None:
    found = GITHUB.search(url or "")
    return found.group("slug").lower() if found else None


@dataclass(frozen=True)
class Standing:
    """Where an install's commit stands against the trusted releases as last fetched.

    ``commit`` is None when the record names no commit or the clone lacks it; ``release`` is the release at it.
    """

    commit: str | None
    release: Release | None
    newest: Release | None
    ahead: bool  # past the newest release, which update never moves back

    @property
    def current(self) -> bool:
        """At or past the newest release; with no release known, nothing is newer."""
        if self.newest is None:
            return True
        return self.commit is not None and (self.commit == self.newest.commit or self.ahead)


def standing(repo: Path, ref: str | None, found: list[Release]) -> Standing:
    """The standing of the commit ``ref`` names among ``found``, the trusted releases oldest first."""
    newest = found[-1] if found else None
    commit = gitops.head(repo, ref) if ref and gitops.has_commit(repo, ref) else None
    at = [r for r in found if r.commit == commit] if commit else []
    ahead = bool(commit and newest and commit != newest.commit and gitops.is_ancestor(repo, newest.commit, commit))
    return Standing(commit, max(at) if at else None, newest, ahead)


@dataclass
class Doctor:
    home: Path
    cwd: Path
    every: bool = False  # --all: every recorded install, not only the active ones
    online: bool = False  # --online: fetch the release tags first
    command: str = "doctor"  # the command to name when the fetch fails
    findings: list[Finding] = field(default_factory=list)
    checked: list[InstallTarget] = field(default_factory=list)

    @property
    def config(self) -> Path:
        return self.home / ".daily-dev" / "config.json"

    @property
    def repo(self) -> Path:
        return clone.path(self.home)

    def add(self, *found: Finding) -> None:
        self.findings.extend(found)

    def problem(self, fid: str, message: str, fix: Fix, install: str | None = None, **kw: Any) -> None:
        self.add(Finding(fid, PROBLEM, message, fix, install, **kw))

    def note(self, fid: str, message: str, fix: Fix = Fix.none, install: str | None = None, **kw: Any) -> None:
        self.add(Finding(fid, NOTE, message, fix, install, **kw))

    # Running

    def _guarded(self, name: str, check: Callable[..., Any], *args: Any, install: str | None = None) -> Any:
        """Run one check; an error it did not expect becomes a finding, of ``install`` when the check is one
        install's, instead of ending the whole run."""
        try:
            return check(*args)
        except Exception as error:  # noqa: BLE001 - doctor reports every other check even when one breaks
            message = f"the {name} check failed: {type(error).__name__}: {error}"
            self.problem("doctor.error", message, Fix.user, install)
            return None

    def run(self) -> list[Finding]:
        shared = self._guarded("config", self._shared_config) or {}
        found = shared.get("repoMode")
        mode = found if isinstance(found, str) else "clone"
        installs = self._installs()
        have_clone = bool(self._guarded("clone", self._clone, mode))
        if have_clone and self.online:
            self._guarded("release fetch", self._fetch, mode)
        self._guarded("prerequisites", self._prerequisites, {t.edition.name: t.edition for t in installs}.values())
        unreadable = self._guarded("records", self._records)
        self._guarded("kept shared settings", self._kept_shared)
        self._guarded("update state", self._update_state)
        self._guarded("merges", self._merges, bool(unreadable))
        if have_clone:
            self._guarded("repo mode", self._mode, found if isinstance(found, str) else None)
            self._guarded("CLI", self._cli, mode)
            source = self._guarded("resolver source", self._resolver_source)
            if source is not None:
                self._drift(
                    "resolver.user",
                    "the resolver's user copy in ~/.daily-dev/bin differs from config/ at the commit the installs are at",
                    None,
                    lambda ws: resolver_install.user_copy(ws, source),
                )
        self._guarded("global gitignore", self._global_ignore)
        if not installs:
            self.problem("install.none", "Daily-Dev is not installed here; run daily-dev install", Fix.user)
        for t in installs:
            label = t.label
            self._guarded("scope", self._scopes, t, install=label)
            if have_clone:
                self._guarded(label, self._install, t, mode, install=label)
        roots = self._repositories(installs)
        for root in roots:
            self._guarded(f"{root}/.daily-dev", self._daily_dev_folder, root)
            self._guarded(f"{root} settings", self._validate, root)
        if not roots:
            self._guarded("user settings", self._validate, None)
        return self.findings

    def _shared_config(self) -> dict[str, Any]:
        try:
            return files.read_json(self.config) or {}
        except ValueError as error:
            self.problem("config.unreadable", f"{self.config} does not parse: {error}; fix it by hand", Fix.user)
            return {}

    def _installs(self) -> list[InstallTarget]:
        """The installs to check: the active one of each edition here, or with --all every live one."""
        every = [t for t in target.installs(self.home) if _live(t)]
        if self.every:
            self.checked = every
            return every
        found = []
        for edition in EDITIONS.values():
            active = target.active(edition, self.cwd, home=self.home)
            if active is not None and _live(active):
                found.append(active)
        self.checked = found
        return found

    def _repositories(self, installs: list[InstallTarget]) -> list[Path]:
        """The repositories whose .daily-dev folder and settings are checked: each install's, and this one."""
        roots = [t.root for t in installs if t.root is not None]
        here = gitops.toplevel(self.cwd)
        if here is not None:
            roots.append(here)
        roots = [r for r in roots if gitops.toplevel(r) is not None]
        seen, out = set(), []
        for root in roots:
            key = os.path.realpath(root)
            if key not in seen:
                seen.add(key)
                out.append(root)
        return out

    # Checks that read state once for the whole machine

    def _clone(self, mode: str) -> bool:
        repo = self.repo
        try:
            exists = clone.check(self.home)
        except Refused as error:
            self.problem("clone.invalid", str(error), Fix.user)
            return False
        if not exists:
            self.problem("clone.missing", f"{repo} does not exist; run daily-dev install, which clones it", Fix.user)
            return False
        wanted = "upstream" if mode == "fork" else "origin"
        url = gitops.try_git(["remote", "get-url", "--", wanted], repo)
        if url is None:
            self.problem(
                "clone.remote",
                f"{repo} has no remote named {wanted}, which repo mode {mode} updates from; "
                f"add it with git -C {repo} remote add {wanted} {clone.UPSTREAM}",
                Fix.user,
            )
        elif _github_slug(url) != _github_slug(clone.UPSTREAM):
            self.problem(
                "clone.remote",
                f"{repo}'s remote {wanted} is {url}, not {clone.UPSTREAM}, which repo mode {mode} expects",
                Fix.user,
            )
        return True

    def _fetch(self, mode: str) -> None:
        """Fetch the upstream remote's default branch and its ``v*`` tags into the release namespace; an unreachable
        remote leaves the releases as last fetched, and a remote that is not upstream's is not fetched from."""
        remote = releases.remote_for(mode)
        if any(f.id == "clone.remote" for f in self.findings):
            self.note(
                "releases.fetch",
                f"{remote} is not Daily-Dev's upstream remote (see clone.remote), so its releases were not fetched; "
                "they are as last fetched",
                Fix.user,
            )
            return
        try:
            _, moved = releases.fetch_branch(self.repo, remote)
        except gitops.GitError as error:
            lines = [line for line in str(error).splitlines() if line.strip()]
            reason = lines[0] if lines else type(error).__name__
            self.note(
                "releases.fetch",
                f"could not fetch the releases from {remote} ({reason}); they are as last fetched. Check that "
                f"{self.repo} can reach it, then run {self.command} --online again",
                Fix.user,
            )
            return
        for warning in moved:
            self.note("releases.moved", warning, Fix.none)

    def _mode(self, recorded: str | None) -> None:
        problem = remotes.mode_mismatch(self.repo, recorded)
        if problem is not None:
            self.problem("clone.mode", f"{self.config}: {problem}", Fix.user)

    def _resolver_source(self) -> Path | None:
        """The ``config/`` the user copy should match: the newest commit the installs are at, or the clone before
        any install; None when the CLI was built from a later commit, whose resolver repair never moves back."""
        ws = Workspace(self.home, dry_run=True)
        try:
            ref = self_install.reference(ws, self.repo)
            built = self_install.built_from(ws, self.repo, self.config)
        except ValueError:
            return self.repo  # config.unreadable says why
        if ref == "HEAD":
            return self.repo
        if self_install.backwards(self.repo, ref, built):
            return None
        return source_tree.extract(self.repo, ref, self.home)

    def _prerequisites(self, editions: Iterable[Edition]) -> None:
        editions = list(editions)
        if shutil.which("git") is None:
            self.problem("prereqs.missing", "git is missing; Daily-Dev and its skills need it", Fix.user)
        peer_off = self._setting("peerReview.mode", "auto") == "off"
        for message in prereqs.missing(editions):
            # A peer-review CLI concerns only the edition whose peer it is; every other tool is shared.
            owner = next((e for e in editions if e.peer and message.startswith(f"{e.peer[0]} is missing")), None)
            if peer_off and owner is not None:
                continue
            self.problem("prereqs.missing", message, Fix.user, edition=owner.name if owner else None)

    def _reader(self, root: Path | None) -> Resolver:
        """A resolver that reads every layer of ``root`` and writes nothing: a missing project copy is read
        through the user copy instead of being restored, which repair does. A tracked copy is refused."""
        if root is None:
            return Resolver(None, home=self.home)
        if gitops.tracked_resolver(root):
            msg = f"git tracks a resolver in {root}/.daily-dev"
            raise Refused(msg)
        resolver = Resolver(root, home=self.home)
        if (root / ".daily-dev" / "bin" / "dd-config").is_file() or not resolver.user_copy.is_file():
            return resolver
        return Resolver(root, home=self.home, executable=resolver.user_copy, cwd=root)

    def _setting(self, key: str, default: Any) -> Any:
        """One setting for the current repository, or its default when the resolver cannot say."""
        try:
            values = self._reader(gitops.toplevel(self.cwd)).get([key], {key: default})
        except (Refused, ResolverError):
            return default
        return values.values.get(key, default)

    def _records(self) -> bool:
        """Repository records that do not parse, share a root with another record, or name a root that is gone or
        no longer a repository; True when one does not parse."""
        unreadable = False
        roots: dict[tuple[str, str], list[Path]] = {}
        for path in sorted((self.home / ".daily-dev" / "projects").glob("*.json")):
            try:
                raw = files.read_json(path) or {}
            except ValueError as error:
                self.problem("record.unreadable", f"{path} does not parse: {error}; fix or remove it", Fix.user)
                unreadable = True
                continue
            for edition in EDITIONS.values():
                obj = raw.get(edition.name)
                if isinstance(obj, dict) and isinstance(obj.get("root"), str):
                    roots.setdefault((edition.name, os.path.realpath(obj["root"])), []).append(path)
        for (name, root), paths in sorted(roots.items()):
            if len(paths) > 1:
                listed = ", ".join(str(p) for p in paths)
                self.problem(
                    "record.collision",
                    f"{len(paths)} records claim the {EDITIONS[name].title} install of {root}: {listed}; "
                    "keep the one the install wrote last and remove the others by hand",
                    Fix.user,
                    edition=name,
                )
        for t in target.installs(self.home):
            if t.root is not None and not t.root.is_dir():
                self._gone(t)
            elif t.root is not None and gitops.toplevel(t.root) is None:
                self.problem(
                    "record.notRepository",
                    f"{t.root} is no longer a git repository, so its {t.edition.title} install cannot be checked; "
                    "restore its .git, or uninstall it with daily-dev uninstall",
                    Fix.user,
                    t.label,
                )
        return unreadable

    def _kept_shared(self) -> None:
        """The claims earlier uninstalls kept on shared settings they left in place: a note, never an install."""
        for t in target.installs(self.home, partial=True, claims=True):
            obj = _safe(t.record).get(t.edition.name)
            if not isinstance(obj, dict) or not records.claim_only(obj):
                continue
            kept = [*(obj.get("settingsAdded") or []), *(obj.get("skillRules") or [])]
            self.note(
                "install.sharedKept",
                f"shared settings kept by an earlier uninstall are still claimed in {t.record} ({len(kept)} "
                "entries); daily-dev uninstall asks about them again",
                Fix.user,
                f"{t.label} (shared settings kept)",
            )

    def _gone(self, t: InstallTarget) -> None:
        question = _question(
            f"repair.dropRecord.{t.edition.name}.{_slug(t.record.stem)}",
            f"{t.root} no longer exists. Drop its {t.edition.title} install record and what the install added outside "
            "the repository? Leave it when the repository is on a drive that is not mounted.",
        )
        repo, home = self.repo, self.home

        def drop(ws: Workspace) -> None:
            mode = (ws.read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode", "clone")
            apply.drop(Context(ws, t, repo, {}, str(mode), plan.prefix(t)))

        self.add(
            Finding(
                "record.gone",
                PROBLEM if self.every else NOTE,
                f"{t.root} no longer exists, but its {t.edition.title} install record {t.record} remains",
                Fix.consent,
                t.label,
                repair=drop,
                question=question,
            )
        )

    def _update_state(self) -> None:
        try:
            saved = state.load(self.home)
        except Refused as error:
            self.problem("update.state", str(error), Fix.user)
            return
        if saved is None:
            return
        if saved.phase == "applying":
            self.problem(
                "update.interrupted",
                f"an update to {saved.head[:12]} stopped partway (run {saved.runId}); daily-dev update resumes it",
                Fix.update,
            )
        else:
            self.note(
                "update.waiting",
                f"an update to {saved.head[:12]} waits for answers (run {saved.runId}, {saved.created}); "
                "daily-dev update continues it, and daily-dev update --restart plans it again",
                Fix.update,
            )

    def _merges(self, skip_orphans: bool = False) -> None:
        """Pending merges, and merge folders under ~/.daily-dev/merges that no record names any more."""
        named: set[str] = set()
        for t in target.installs(self.home, partial=True):
            obj = (_safe(t.record)).get(t.edition.name)
            pending = obj.get("pendingMerges") if isinstance(obj, dict) else None
            if not isinstance(pending, dict) or not pending:
                continue
            for entry in pending.values():
                if isinstance(entry, dict) and isinstance(entry.get("folder"), str):
                    named.add(os.path.realpath(entry["folder"]))
            self.problem(
                "merges.pending",
                f"{', '.join(sorted(pending))} wait for their merge; review each result folder, then run "
                "daily-dev update --finish-merges",
                Fix.update,
                t.label,
            )
        top = merge.root(self.home)
        if skip_orphans:
            return  # a record that does not parse may name some of them
        if not top.is_dir() or top.is_symlink():
            return
        for run_dir in sorted(p for p in top.iterdir() if _real_dir(p)):
            entries = list(run_dir.iterdir())
            installs = [i for i in entries if _real_dir(i)]
            skill_entries = [s for i in installs for s in i.iterdir()]
            merges = [s for s in skill_entries if _real_dir(s) and (s / "manifest.json").is_file()]
            merges = [s for s in merges if merge.inside(self.home, s)]
            orphans = [s for s in merges if os.path.realpath(s) not in named]
            # The whole run goes only when it holds nothing but merges, none still named; else only those merges.
            only_merges = len(installs) == len(entries) and len(merges) == len(skill_entries)
            for folder in [run_dir] if only_merges and merges and len(orphans) == len(merges) else orphans:
                self._orphan(folder)

    def _orphan(self, folder: Path) -> None:
        def trash(ws: Workspace) -> None:
            ws.remove(folder)
            ws.change(folder, "", Action.removed)

        rel = folder.relative_to(merge.root(self.home))
        self.note(
            "merges.orphaned",
            f"{folder} holds a merge that no install record names any more, left by a newer merge or a finished update",
            Fix.consent,
            repair=trash,
            question=_question(
                f"repair.trashMerge.{_slug(str(rel))}", f"Move the orphaned merge folder {folder} to the trash?"
            ),
        )

    def _cli(self, mode: str) -> None:
        ws = Workspace(self.home, dry_run=True)
        try:
            ref = self_install.reference(ws, self.repo)
            tag = self_install.release_at(self.repo, ref, mode) if ref != "HEAD" else None
            # With no recorded commit the clone has, there is no release the installs are at, and the clone's
            # checkout is no measure of the CLI, so doctor makes no claim; install judges the CLI against the
            # release it installs.
            outdated = ref != "HEAD" and self_install.needed(ws, self.repo, self.config, ref=ref, tag=tag)
        except ValueError:
            outdated, ref = False, "HEAD"  # config.unreadable says why
        if outdated:
            self.note(
                "cli.outdated",
                f"daily-dev was not built from cli/ at {ref[:12]}, the commit the installs are at ({self.repo}); "
                "daily-dev update "
                "--allow-self-update reinstalls it",
                Fix.update,
            )
        if shutil.which("daily-dev") is None:
            hint = self_install.path_hint()
            self.note("cli.path", hint or "daily-dev is not on PATH; reinstall it with uv tool install", Fix.user)

    # One install

    def _scopes(self, t: InstallTarget) -> None:
        """Both scopes of one edition for the same repository: a User skill shadows (or, in Codex, collides with)
        the repository's copy."""
        if t.scope is not Scope.repository:
            return
        user = next((u for u in target.installs(self.home) if u.edition == t.edition and u.scope is Scope.user), None)
        if user is not None:
            self.problem(
                "scope.both",
                f"{t.edition.title} is installed in User scope and in Repository scope for {t.root}; uninstall one "
                "with daily-dev uninstall",
                Fix.user,
                t.label,
            )

    def _context(self, ws: Workspace, t: InstallTarget, mode: str) -> Context:
        return recorded_context(ws, t, self.repo, mode)

    def _install(self, t: InstallTarget, mode: str) -> None:
        label = t.label
        if (problem := t.config_home_problem()) is not None:
            self.problem("install.configHome", problem, Fix.user, label)
            return  # its files are not where this environment looks, so nothing else is checked
        env = t.edition.config_env
        if t.uses_config_home and not Path(os.environ.get(env) or "/").is_absolute():
            self.note(
                "install.configHomeRelative",
                f"{env} is the relative path {os.environ[env]}, so the folder it names changes with the working "
                f"directory (here {t.config_home}); set it to an absolute path",
                Fix.user,
                label,
            )
        if not self._readable(t, label):
            return
        probe = self._context(Workspace(self.home, dry_run=True), t, mode)
        version = plan.recorded_version(probe)
        if records.unmigrated(_safe(t.record), t.edition.name):
            self.problem(
                "update.migrations",
                f"{t.record} names the install's commit as lastUpdateHead, the key an earlier daily-dev wrote, so "
                "its parts are not checked; daily-dev update migrates the record",
                Fix.update,
                label,
            )
        elif version < t.edition.config_version:
            self.problem(
                "update.migrations",
                f"the install is at version {version} and Daily-Dev at {t.edition.config_version}; daily-dev update "
                "runs the pending migrations",
                Fix.update,
                label,
            )
        self._behind(probe, label)
        self._release(probe, mode, label)
        if "sl" in t.edition.settings and plan.recorded(probe, "autoMode") is None:
            self.note(
                "settings.autoMode",
                "the install does not record whether you use auto mode, so the skill permissions were not checked; "
                "daily-dev update asks",
                Fix.update,
                label,
            )

        source = self._source(probe, mode, label)
        if source is None:
            self._edition_notes(probe, label)
            return
        root, ref = source

        def ctx_of(ws: Workspace) -> Context:
            return dataclasses.replace(self._context(ws, t, mode), source_root=root, ref=ref)

        steps: list[tuple[str, str, Callable[[Context], None]]] = [
            ("skills.missing", "skills are missing", skills_step),
            ("settings.missing", "settings Daily-Dev needs are missing", settings_step),
            ("gitignore.missing", "ignore rules are missing", _ignore_step),
            ("additions.missing", "sections of the instruction additions are missing", instructions.plan),
            ("hooks.missing", "hook scripts or registrations are missing or changed", hooks.plan),
            ("rules.missing", "managed permission rules are missing", presets.plan),
            ("resolver.project", "the resolver's project copy is missing or differs from the user copy", _project_step),
            ("mcp.drift", "MCP servers differ from the settings that choose them", mcp.plan),
        ]
        for fid, what, step in steps:
            self._drift(fid, what, t, lambda ws, step=step: step(ctx_of(ws)))
        at = ctx_of(probe.ws)
        self._skill_notes(at, label)
        self._additions_changed(at, label)
        self._edition_notes(at, label)

    def _source(self, probe: Context, mode: str, label: str) -> tuple[Path | None, str] | None:
        """Where the install's parts come from: the source tree at its ``ref`` (the clone for link mode), or at the
        newer release a committed install's files already hold; None when the clone lacks the ``ref``."""
        try:
            at = missing.at_ref(probe)
        except missing.NoRef:
            return None  # the update.behind note says so
        newer = missing.updated_elsewhere(probe, missing.trusted(self.repo, mode))
        if newer is None:
            return at.source_root, str(at.ref)
        self.note(
            "update.elsewhere",
            f"updated elsewhere: the committed files match {newer.tag}, newer than this machine's record at "
            f"{str(at.ref)[:12]}; daily-dev update records that release without rewriting them",
            Fix.update,
            label,
        )
        return source_tree.extract(self.repo, newer.commit, self.home), newer.commit

    def _readable(self, t: InstallTarget, label: str) -> bool:
        ok = True
        paths = [t.settings(kind) for kind in t.edition.settings]
        if "toml" in t.edition.settings and t.root is not None:
            paths.append(t.user_settings("toml"))  # where Codex keeps the project's trust
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8") if path.is_file() else None
                if text is not None:
                    tomlkit.parse(text) if path.suffix == ".toml" else _json_object(text, path)
            except (ValueError, TypeError, tomlkit.exceptions.TOMLKitError) as error:
                self.problem("settings.unreadable", f"{path} does not parse: {error}; fix it by hand", Fix.user, label)
                ok = False
        try:
            files.read_json(t.record)
        except ValueError as error:
            self.problem("record.unreadable", f"{t.record} does not parse: {error}; fix it by hand", Fix.user, label)
            ok = False
        return ok

    def _behind(self, ctx: Context, label: str) -> None:
        """Commits in the clone past the install's ref. Only a link-mode install follows the clone's HEAD, so only
        its note names an update; for a copy-mode install the note only says that unreleased commits exist, and a
        newer release is the update.release note's."""
        last = missing.recorded_ref(ctx)
        if last is None:
            return
        if not gitops.has_commit(self.repo, last):
            self.note(
                "update.behind",
                f"the clone does not have the install's ref {last[:12]}, so repair puts back nothing for this install; "
                "daily-dev update moves it to a release the clone has",
                Fix.update,
                label,
            )
            return
        count = gitops.try_git(["rev-list", "--count", f"{last}..HEAD"], self.repo)
        if count and count != "0":
            self.note(
                "update.behind",
                f"the clone is {count} commit{'s' if count != '1' else ''} past the install's ref; daily-dev update "
                "moves an install only to a newer release, and a link-mode install to the clone's HEAD",
                Fix.update if missing.linked(ctx) else Fix.none,
                label,
            )

    def _release(self, ctx: Context, mode: str, label: str) -> None:
        """A trusted release newer than the install's commit, from the tags as last fetched; a link-mode install
        follows the clone instead, and a ref the clone lacks is the update.behind note's."""
        ref = missing.recorded_ref(ctx)
        if missing.linked(ctx) or ref is None or not gitops.has_commit(self.repo, ref):
            return
        at = standing(self.repo, ref, missing.trusted(self.repo, mode))
        if at.current or at.newest is None:
            return
        now = at.release.tag if at.release is not None else str(at.commit)[:12]
        self.note(
            "update.release",
            f"{at.newest.tag} is the newest release, and the install is at {now}; daily-dev update moves it to a "
            "newer release",
            Fix.update,
            label,
        )

    def _drift(self, fid: str, what: str, t: InstallTarget | None, step: Callable[[Workspace], None]) -> None:
        """Run ``step`` as a dry run; each change it would make, apart from the record's own, is the finding."""
        ws = Workspace(self.home, dry_run=True)
        label = t.label if t is not None else None
        try:
            step(ws)
            ws.apply()
        except (StepFailed, Refused, ResolverError, gitops.GitError, OSError, ValueError) as error:
            if fid == "resolver.project" and isinstance(error, Refused) and t is not None and t.root is not None:
                self._tracked_resolver(t.root, label)
            elif fid == "resolver.project" and any(f.id == "resolver.user" for f in self.findings):
                # The user copy is missing or broken; repair restores it first, then the project copy from it.
                self.problem(fid, f"{what} (the user copy is restored first)", Fix.auto, label, repair=step)
            else:
                self.problem(f"{fid}.error", f"{what}, and the check failed: {error}", Fix.user, label)
            return
        for warning in ws.warnings:
            self.note(f"{fid.split('.')[0]}.kept", warning, Fix.none, label)
        ignored = {str(self.config), *(str(t.record) for t in [t] if t is not None)}
        changes = [c for c in ws.changes if c.file not in ignored]
        if changes:
            self.problem(fid, f"{what}: {_describe(changes)}", Fix.auto, label, changes=changes, repair=step)

    def _skill_notes(self, ctx: Context, label: str) -> None:
        if ctx.answer("skillMode") != "link":
            missing = {n for n in skills.names(ctx) if not (ctx.target.skills / n).exists()}
            differing = [n for n in skills.edited(ctx) if n not in missing]
            if differing:
                self.note(
                    "skills.differ",
                    f"{len(differing)} installed skill{'s differ' if len(differing) != 1 else ' differs'} from the "
                    f"clone, customized or outdated ({', '.join(differing[:5])}); daily-dev update asks about each",
                    Fix.update,
                    label,
                )
        for name in clone.skill_names(self.repo, ctx.edition.source):
            old = name.removeprefix("dd-")
            folder = ctx.target.skills / old
            if old != name and (folder / "SKILL.md").is_file() and not folder.is_symlink():
                self._leftover(folder, name, label, ctx.root_for(folder))

    def _leftover(self, folder: Path, name: str, label: str, root: Path | None) -> None:
        def trash(ws: Workspace) -> None:
            ws.remove(folder, root=root)
            ws.change(folder, "", Action.removed)

        self.note(
            "skills.leftover",
            f"{folder} may be {name} from before the skills took the dd- prefix, or a skill of your own",
            Fix.consent,
            label,
            repair=trash,
            question=_question(
                f"repair.trashLeftover.{_slug(str(folder))}",
                f"Move {folder} to the trash? Choose this only when it is an old copy of {name}, not a skill of your "
                "own.",
            ),
        )

    def _additions_changed(self, ctx: Context, label: str) -> None:
        try:
            changed = instructions.differing(ctx)
        except (ValueError, OSError, Refused):
            return
        for path, section, _ in changed:
            self.note(
                "additions.changed",
                f'the section "{section.title}" in {path} differs from Daily-Dev\'s; daily-dev update asks whether to '
                "replace it",
                Fix.update,
                label,
            )

    def _edition_notes(self, ctx: Context, label: str) -> None:
        t, ws = ctx.target, ctx.ws
        if "sl" in t.edition.settings:
            personal = _safe(t.settings("sl"))
            if (
                "statusLine" in (ctx.added_settings() or [])
                and personal.get("statusLine") != claude_settings.STATUS_LINE
            ):
                self.note("settings.statusLine", "the status line install added is gone or changed", Fix.none, label)
            here = gitops.toplevel(self.cwd)
            if t.root is not None and here is not None and os.path.realpath(here) != os.path.realpath(t.root):
                self.note(
                    "scope.cwd",
                    f"Claude Code loads hooks and the other .claude/settings.json values only from the folder it starts "
                    f"in, {t.root}, not {here}",
                    Fix.none,
                    label,
                )
        if "toml" in t.edition.settings:
            doc = ws.read_toml(t.settings("toml"))
            states = []
            for key, name in (
                (["features", "default_mode_request_user_input"], "structured user input"),
                (["agents", "max_threads"], "the raised subagent limit"),
            ):
                value = tomlfile.get(doc, key)
                states.append(f"{name} is {'off' if value is None or value is False else 'on'}")
            self.note("settings.optional", "optional Codex settings: " + ", ".join(states), Fix.none, label)
            if t.root is not None:
                user = ws.read_toml(t.user_settings("toml"))
                if tomlfile.plain_value(tomlfile.get(user, codex_settings.trust_entry(ctx))) != "trusted":
                    self.problem(
                        "codex.trust",
                        f"Codex does not trust {t.root}, so it ignores its .codex/config.toml and hooks; accept Codex's "
                        "trust prompt in the next session there",
                        Fix.user,
                        label,
                    )
            if any(hooks.enabled(ctx, f) for f in hooks.FEATURES):
                self.note(
                    "codex.hookTrust",
                    "Codex runs a new or changed hook only once you trust it in /hooks; doctor cannot check that",
                    Fix.user,
                    label,
                )

    # One repository

    def _global_ignore(self) -> None:
        """A global ``.daily-dev/`` line, which setup added before, hides the durable files every repository shares."""
        lines = gitignore.global_lines(self.home)
        if not lines:
            return
        path = gitignore.global_file(self.home)

        def remove(ws: Workspace) -> None:
            gitignore.remove_lines(ws, path, lines, root=None)

        self.problem(
            "gitignore.global",
            f"{path} ignores .daily-dev/ in every repository, so plans, specs, and other durable files there never "
            "show up in git; each repository's .daily-dev/.gitignore now keeps the personal paths out instead",
            Fix.consent,
            repair=remove,
            question=_question(
                "repair.globalIgnore",
                f"Remove {', '.join(sorted(set(lines)))} from {path}? Durable files in .daily-dev/ of your "
                "repositories, such as plans and specs, then show up in git as untracked files.",
            ),
        )

    def _template(self) -> str | None:
        """The must-ignore lines as the resolver's user copy writes them, else as the clone has them."""
        for path in (self.home / ".daily-dev" / "bin", self.repo / "config"):
            try:
                return (path / gitignore.TEMPLATE[1]).read_text(encoding="utf-8")
            except OSError:
                continue
        return None

    def _daily_dev_folder(self, root: Path) -> None:
        """``.daily-dev/.gitignore`` keeps the personal and temporary paths out of git, and git tracks none of them."""
        personal = gitops.ls_files(root, *PERSONAL)
        if personal:
            self._untrack(
                root,
                personal,
                ["/handoff/", "/retro-ledger.jsonl", "/config.local.json"],
                "personal",
                f"git tracks {', '.join(personal[:3])} in {root}; handoffs, the retro ledger, and the local settings "
                "layer can hold personal data or secrets",
            )
        self._hidden_folder(root)
        template = self._template()
        if template is None or not (root / ".daily-dev").is_dir():
            return  # a repository without .daily-dev/ has nothing to keep out yet; the first bin sync writes it
        # The lines the untrack fix adds are left out, so the two repairs never add one twice.
        handled = {"handoff", "retro-ledger.jsonl", "config.local.json"} if personal else set()
        missing = [
            line for line in gitignore.folder_missing(root, template) if gitignore.ignore_key(line) not in handled
        ]
        if missing:

            def ignore(ws: Workspace) -> None:
                gitignore.write_folder(ws, root, template)

            self.problem(
                "gitignore.daily-dev",
                f"{gitignore.folder_file(root)} lacks {', '.join(missing)}, so git could pick up personal or "
                "temporary files",
                Fix.auto,
                repair=ignore,
            )

    def _hidden_folder(self, root: Path) -> None:
        """A ``/.daily-dev/`` line an earlier Repository install added hides the folder, its ``.gitignore`` too."""
        found = gitignore.repository_lines(root)
        if not found:
            return

        def remove(ws: Workspace) -> None:
            for path, lines in found:
                gitignore.remove_lines(ws, path, lines, root=root if path == root / ".gitignore" else None)

        where = " and ".join(f"{', '.join(sorted(set(lines)))} in {path}" for path, lines in found)
        self.problem(
            "gitignore.repository",
            f"{where} ignores all of {root}/.daily-dev, so git never reads .daily-dev/.gitignore and plans, specs, "
            "and other durable files there never show up in git",
            Fix.consent,
            repair=remove,
            question=_question(
                f"repair.folderIgnore.{_slug(str(root))}",
                f"Remove {where}? The durable files in {root}/.daily-dev, such as plans and specs, then show up in "
                "git as untracked files, and .daily-dev/.gitignore keeps the personal ones out.",
            ),
        )

    def _tracked_resolver(self, root: Path, label: str | None) -> None:
        paths = gitops.tracked_resolver(root)
        if paths:
            self._untrack(
                root,
                paths,
                [],
                "resolver",
                f"git tracks a resolver in {root}/.daily-dev ({', '.join(paths[:3])}); anyone who can push could "
                "change what skills run",
                label,
            )

    def _untrack(
        self, root: Path, paths: list[str], lines: list[str], kind: str, message: str, label: str | None = None
    ) -> None:
        def untrack(ws: Workspace) -> None:
            for path in paths:
                ws.change(root / path, "index", Action.removed)

            def run() -> None:
                gitops.git(["rm", "-r", "--cached", "--quiet", "--", *paths], root)

            ws.act(run)
            if lines:
                gitignore.append_lines(ws, gitignore.folder_file(root), lines, root=root)

        qid = f"repair.untrack.{kind}.{_slug(str(root))}"
        if any(f.question is not None and f.question.id == qid for f in self.findings):
            return
        extra = f" and add {', '.join(lines)} to .daily-dev/.gitignore" if lines else ""
        self.problem(
            f"tracked.{kind}",
            message,
            Fix.consent,
            label,
            repair=untrack,
            question=_question(
                qid,
                f"Stop tracking {', '.join(paths[:5])} in {root} (git rm --cached, keeping the files){extra}? You "
                "commit the result.",
            ),
        )

    def _validate(self, root: Path | None) -> None:
        if root is not None and gitops.tracked_resolver(root):
            self._tracked_resolver(root, None)
            return
        try:
            resolver = self._reader(root)
            out = resolver.run(["validate"])
            known = resolver.run(["show"]).data
        except (Refused, ResolverError) as error:
            self.problem(
                "settings.resolver", f"the settings in {root or 'the user layer'} cannot be checked: {error}", Fix.user
            )
            return
        data = out.data if isinstance(out.data, dict) else {}
        settings = known.get("settings", {}) if isinstance(known, dict) else {}
        layers = {str(self.config): "user"}
        if root is not None:
            layers[str(root / ".daily-dev.json")] = "team"
            layers[str(gitops.main_checkout(root) / ".daily-dev" / "config.local.json")] = "local"
        for line in data.get("problems", []):
            self._invalid(resolver, line, layers, settings)

    def _invalid(self, resolver: Resolver, line: str, layers: dict[str, str], settings: dict[str, Any]) -> None:
        if any(f.id == "settings.invalid" and f.message.startswith(line) for f in self.findings):
            return  # the user layer's problems turn up once for each repository
        found = VALIDATE_LINE.match(line)
        layer = layers.get(found.group("path")) if found else None
        key = found.group("key") if found else None
        if found is not None and found.group("problem").startswith("is retired and ignored"):
            # A retired key is not a current setting, so unsetting it is not the repair: migrating it is.
            self.problem("settings.invalid", f"{line}; or run /dd-config to migrate it", Fix.user)
            return
        if found is None or layer is None or key not in settings:
            self.problem("settings.invalid", f"{line}; fix it with daily-dev config or by hand", Fix.user)
            return

        def unset(ws: Workspace) -> None:
            ws.change(found.group("path"), key, Action.removed)

            def run() -> None:
                out = resolver.run(["unset", key, "--layer", layer])
                if out.code != 0:
                    msg = f"dd-config unset {key} failed: {out.stderr.strip() or out.stdout.strip()}"
                    raise StepFailed(msg)

            ws.act(run)

        team = " (a tracked file you then commit)" if layer == "team" else ""
        self.problem(
            "settings.invalid",
            line,
            Fix.consent,
            repair=unset,
            question=_question(
                f"repair.unset.{layer}.{_slug(found.group('path') + ':' + key)}",
                f"Remove the invalid {key} from the {layer} layer, {found.group('path')}{team}, so the next layer "
                "applies? To set another value instead, use daily-dev config set.",
            ),
        )


# The steps a check reruns, as install runs them; each reads the install's recorded answers from its context.


def recorded_context(ws: Workspace, t: InstallTarget, repo: Path, mode: str) -> Context:
    """The install's context, answering install's questions with what the record holds.

    The optional Codex features are left as they are (doctor reports them as notes), and an unrecorded auto-mode
    answer skips the skill permissions, which update asks about instead.
    """
    ctx = Context(ws, t, repo, {}, mode, plan.prefix(t))
    answers = recorded.answers(ctx)
    p = ctx.prefix
    if "sl" in t.edition.settings and f"{p}.autoMode" not in answers:
        answers[f"{p}.autoMode"] = "auto"
    for key in ("userInput", "maxThreads"):
        if f"{p}.{key}" in answers:
            answers[f"{p}.{key}"] = "skip"
    return dataclasses.replace(ctx, answers=answers)


def skills_step(ctx: Context, only: str | None = None) -> None:
    """Only the missing skills (or just ``only``), or in link mode the missing and dead links; a copy that differs
    stays."""
    if ctx.answer("skillMode") == "link" and only is None:
        apply.link_refresh(ctx)
        return
    root = ctx.root_for(ctx.target.skills)
    for name in [only] if only is not None else skills.names(ctx):
        if ctx.answer("skillMode") == "link":
            dest = ctx.target.skills / name
            if not dest.exists() and not dest.is_symlink():
                ctx.ws.change(dest, "", Action.added, str(ctx.source("skills", name)))
                ctx.ws.act(apply._link(ctx.source("skills", name), dest))
            continue
        dest = ctx.target.skills / name
        if (
            not dest.exists()
            and not dest.is_symlink()
            and copy_tree(ctx.ws, ctx.source("skills", name), dest, root=root)
        ):
            ctx.ws.change(dest, "", Action.added)


def settings_step(ctx: Context) -> None:
    if "s" in ctx.edition.settings:
        claude_settings.plan(ctx, status_line=False)
    if "toml" in ctx.edition.settings:
        codex_settings.plan(ctx, trust_step=False)


def _ignore_step(ctx: Context) -> None:
    gitignore.exclude_lines(ctx)
    gitignore.daily_dev_folder(ctx)


def _project_step(ctx: Context) -> None:
    if ctx.target.root is not None:
        resolver_install.init(ctx.ws, ctx.target.root)


def _json_object(text: str, path: Path) -> None:
    if not isinstance(json.loads(text), dict):
        msg = f"{path} does not hold a JSON object"
        raise TypeError(msg)


def _safe(path: Path) -> dict[str, Any]:
    try:
        return files.read_json(path) or {}
    except ValueError:
        return {}


def _live(t: InstallTarget) -> bool:
    """A User install, or a Repository install whose root is still a git repository; the rest are records only."""
    return t.root is None or (t.root.is_dir() and gitops.toplevel(t.root) is not None)


def _real_dir(path: Path) -> bool:
    """A folder that is not a link; a merge scan never follows one out of ~/.daily-dev/merges."""
    return path.is_dir() and not path.is_symlink()
