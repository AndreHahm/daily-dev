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
        "codex": {"lastUpdateHead": "abc", "excludeSkills": ["dd-x"], "futureKey": 1},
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
    assert data["codex"] == {"lastUpdateHead": "abc", "excludeSkills": ["dd-y"], "futureKey": 1, "configVersion": 6}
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
    assert patch(config, [(["codex", "lastUpdateHead"], "abc"), (["claude", "x"], REMOVE)]) == []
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
