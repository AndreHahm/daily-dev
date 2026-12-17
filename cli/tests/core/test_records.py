import json

import pytest
from pydantic import ValidationError

from daily_dev.core import records
from daily_dev.core.records import REMOVE, patch
from daily_dev.core.result import Action


@pytest.fixture
def config(home):
    path = home / ".daily-dev" / "config.json"
    path.parent.mkdir(parents=True)
    data = {
        "zeta": "kept",
        "repoMode": "fork",
        "settings": {"reviews": {"rounds": 2}},
        "codex": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "excludeSkills": ["dd-x"], "futureKey": 1},
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def test_a_real_shaped_record_validates(config):
    record = records.load(config)
    assert isinstance(record, records.SharedConfig)
    assert record.codex is not None
    assert record.codex.excludeSkills == ["dd-x"]
    assert records.edition_record(config, "claude") is None


def test_patch_keeps_key_order_unknown_keys_and_creates_no_other_edition(config):
    changes = patch(config, [(["codex", "configVersion"], 6), (["codex", "excludeSkills"], ["dd-y"])])
    assert [(c.key, c.action) for c in changes] == [
        ("codex.configVersion", Action.added),
        ("codex.excludeSkills", Action.changed),
    ]
    data = json.loads(config.read_text(encoding="utf-8"))
    assert list(data) == ["zeta", "repoMode", "settings", "codex"]
    assert data["codex"] == {
        "ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "excludeSkills": ["dd-y"],
        "futureKey": 1,
        "configVersion": 6,
    }
    assert "claude" not in data


def test_patch_rereads_the_file_so_the_resolvers_settings_survive(config):
    data = json.loads(config.read_text(encoding="utf-8"))
    data["settings"]["reviews"]["rounds"] = 5
    config.write_text(json.dumps(data), encoding="utf-8")
    patch(config, [(["codex", "linkSkills"], True)])
    assert json.loads(config.read_text(encoding="utf-8"))["settings"] == {"reviews": {"rounds": 5}}


def test_patch_never_edits_settings(config):
    with pytest.raises(ValueError, match="settings resolver"):
        patch(config, [(["settings", "x"], 1)])


def test_patch_with_no_change_does_not_write(config):
    before = config.stat().st_mtime_ns
    assert (
        patch(config, [(["codex", "ref"], "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"), (["claude", "x"], REMOVE)]) == []
    )
    assert config.stat().st_mtime_ns == before
    assert "claude" not in json.loads(config.read_text(encoding="utf-8"))


def test_dry_run_reports_without_writing(config):
    before = config.read_text(encoding="utf-8")
    assert patch(config, [(["codex", "linkSkills"], True)], dry_run=True)
    assert config.read_text(encoding="utf-8") == before


def test_removing_the_last_edition_deletes_an_empty_project_record(home):
    path = home / ".daily-dev" / "projects" / "r.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"claude": {"root": "/r"}}), encoding="utf-8")
    changes = patch(path, [(["claude"], REMOVE)], delete_when_empty=True)
    assert [(c.key, c.action) for c in changes] == [("claude", Action.removed), ("", Action.removed)]
    assert not path.exists()


def test_an_invalid_record_is_rejected_before_any_write(config):
    config.write_text(json.dumps({"repoMode": "mirror"}), encoding="utf-8")
    with pytest.raises(ValidationError):
        patch(config, [(["codex", "x"], 1)])
    with pytest.raises(ValidationError):
        patch(config.parent / "projects-x.json", [(["claude", "configVersion"], "nine")])


def test_a_change_of_type_is_a_change(config):
    assert patch(config, [(["codex", "linkSkills"], 1)])
    assert [c.action for c in patch(config, [(["codex", "linkSkills"], True)])] == [Action.changed]


def test_same():
    from daily_dev.core.values import same

    assert same({"a": [1, {"b": True}]}, {"a": [1, {"b": True}]})
    assert not same(1, True)
    assert not same([1], [1.0])
    assert not same({"a": 1}, {"b": 1})


def test_installed_holds_skill_names_and_sections(config):
    data = json.loads(config.read_text(encoding="utf-8"))
    data["codex"]["installed"] = {
        "skills": ["dd-help", "dd-config"],
        "sections": [{"file": "/home/me/AGENTS.md", "title": "Skill Loading"}],
    }
    config.write_text(json.dumps(data), encoding="utf-8")
    rec = records.edition_record(config, "codex")
    installed = rec.installed if rec is not None else None
    assert installed is not None and installed.skills == ["dd-help", "dd-config"]
    assert installed.sections[0].file == "/home/me/AGENTS.md"


@pytest.mark.parametrize(
    "installed",
    [
        {"skills": ["../x"], "sections": []},
        {"skills": ["dd-help/../../x"], "sections": []},
        {"skills": ["help"], "sections": []},
        {"skills": [], "sections": [{"file": "AGENTS.md", "title": "Skill Loading"}]},
        {"skills": [], "sections": [{"file": "/a/AGENTS.md", "title": "Two\nlines"}]},
        {"skills": [], "sections": [{"file": "/a/AGENTS.md"}]},
        {"skills": [], "sections": [{"file": "/home/u/../../etc/passwd", "title": "Skill Loading"}]},
        {"skills": [], "sections": [{"file": "/home/u//AGENTS.md", "title": "Skill Loading"}]},
        {"skills": [], "sections": [{"file": "/home/u/./AGENTS.md", "title": "Skill Loading"}]},
        {"skills": [], "sections": [{"file": "/home/u/", "title": "Skill Loading"}]},
    ],
    ids=[
        "parent",
        "nested-parent",
        "no-prefix",
        "relative-file",
        "two-line-title",
        "no-title",
        "dot-dot-file",
        "double-slash-file",
        "dot-file",
        "trailing-slash-file",
    ],
)
def test_a_malformed_installed_is_rejected(config, installed):
    data = json.loads(config.read_text(encoding="utf-8"))
    data["codex"]["installed"] = installed
    config.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError):
        records.load(config)
    with pytest.raises(ValidationError):
        patch(config, [(["codex", "configVersion"], 9)])  # no edit writes a malformed record back


def test_only_update_reads_the_old_key_as_the_commit():
    a = "a" * 40
    assert records.completed_ref({"ref": a, "lastUpdateHead": "old"}) == a
    assert records.completed_ref({"lastUpdateHead": "old"}) is None
    assert records.completed_ref({"ref": ""}) is None
    assert records.completed_ref({"ref": 3}) is None
    assert records.completed_ref(None) is None
    assert records.legacy_ref({"ref": a, "lastUpdateHead": "old"}) == a
    assert records.legacy_ref({"lastUpdateHead": "old"}) == "old"
    assert records.legacy_ref({"lastUpdateHead": ""}) is None


def test_a_record_an_earlier_daily_dev_wrote_is_unmigrated():
    a = "a" * 40
    assert records.unmigrated({"codex": {"lastUpdateHead": a}}, "codex")
    assert not records.unmigrated({"codex": {"ref": a, "lastUpdateHead": a}}, "codex")
    assert not records.unmigrated({"codex": {"excludeSkills": []}}, "codex")
    # Claude's keys once sat at the top level; Codex's never did.
    assert records.unmigrated({"lastUpdateHead": a}, "claude")
    assert records.unmigrated({"lastUpdateHead": a, "claude": {"excludeSkills": []}}, "claude")
    assert not records.unmigrated({"lastUpdateHead": a, "claude": {"ref": a}}, "claude")
    assert not records.unmigrated({"lastUpdateHead": a}, "codex")
    assert not records.unmigrated(None, "claude")


@pytest.mark.parametrize("ref", ["main", "HEAD", "abc123", "A" * 40, "a" * 39, "a" * 41, "-" + "a" * 39])
def test_a_ref_must_be_a_full_commit_id(config, ref):
    data = json.loads(config.read_text(encoding="utf-8"))
    data["codex"]["ref"] = ref
    config.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match="not a full commit id"):
        records.load(config)


def test_a_full_commit_id_of_either_hash_is_a_ref(config):
    for ref in ("0" * 40, "f" * 64):
        patch(config, [(["codex", "ref"], ref)])
        rec = records.edition_record(config, "codex")
        assert rec is not None and rec.ref == ref
