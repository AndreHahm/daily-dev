import errno
import os
import sys
from pathlib import Path

import pytest

from daily_dev.core import files
from daily_dev.core.files import TrashUnavailable, atomic_write, trash
from daily_dev.core.result import Refused


def test_atomic_write_keeps_the_mode_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("old", encoding="utf-8")
    path.chmod(0o600)
    atomic_write(path, "new", root=None)
    assert path.read_text(encoding="utf-8") == "new"
    assert path.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


def test_atomic_write_creates_a_new_file_with_the_umask(tmp_path):
    old = os.umask(0o027)
    try:
        atomic_write(tmp_path / "a" / "b.json", "x", root=None)
    finally:
        os.umask(old)
    assert (tmp_path / "a" / "b.json").stat().st_mode & 0o777 == 0o640


def test_atomic_write_removes_its_temp_file_on_failure(tmp_path, monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError(errno.EIO, "disk")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="disk"):
        atomic_write(tmp_path / "f", "x", root=None)
    assert list(tmp_path.iterdir()) == []


def test_under_home_a_symlinked_file_is_written_through(tmp_path):
    home = tmp_path / "home"
    real = tmp_path / "dotfiles" / "config.json"
    real.parent.mkdir()
    real.write_text("{}", encoding="utf-8")
    home.mkdir()
    (home / "config.json").symlink_to(real)
    atomic_write(home / "config.json", "new", home=home, root=None)
    assert (home / "config.json").is_symlink()
    assert real.read_text(encoding="utf-8") == "new"


def test_outside_home_a_symlink_is_refused(tmp_path):
    (tmp_path / "real").write_text("x", encoding="utf-8")
    (tmp_path / "link").symlink_to(tmp_path / "real")
    with pytest.raises(Refused, match="outside the home folder"):
        atomic_write(tmp_path / "link", "y", home=tmp_path / "home", root=None)


@pytest.mark.parametrize("where", ["file", "folder"])
def test_in_a_repository_a_symlink_is_refused(tmp_path, where):
    root = tmp_path / "repo"
    (root / ".claude").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    if where == "file":
        (root / ".claude" / "settings.json").symlink_to(outside / "settings.json")
        path = root / ".claude" / "settings.json"
    else:
        (root / ".claude" / "hooks").symlink_to(outside)
        path = root / ".claude" / "hooks" / "dd-x.sh"
    with pytest.raises(Refused, match="symbolic link"):
        atomic_write(path, "x", root=root)
    assert list(outside.iterdir()) == []


def test_in_a_repository_a_path_outside_it_is_refused(tmp_path):
    (tmp_path / "repo").mkdir()
    with pytest.raises(Refused, match="outside the repository"):
        atomic_write(tmp_path / "repo" / ".." / "elsewhere", "x", root=tmp_path / "repo")


def test_in_a_repository_whose_path_holds_a_symlink_writes_inside_it(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "alias").symlink_to(tmp_path / "real")
    atomic_write(tmp_path / "alias" / ".codex" / "config.toml", "x", root=tmp_path / "alias")
    assert (tmp_path / "real" / ".codex" / "config.toml").read_text(encoding="utf-8") == "x"


def test_json_keeps_key_order_and_unicode(tmp_path):
    path = tmp_path / "c.json"
    files.write_json(path, {"z": 1, "a": "ë"}, root=None)
    assert path.read_text(encoding="utf-8") == '{\n  "z": 1,\n  "a": "ë"\n}\n'
    assert list(files.read_json(path) or {}) == ["z", "a"]
    assert files.read_json(tmp_path / "missing.json") is None
    (tmp_path / "list.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        files.read_json(tmp_path / "list.json")


def test_temp_dir_uses_the_template_under_tmpdir(home, tmp_path):
    folder = files.temp_dir("update")
    assert folder.parent == tmp_path / "tmp"
    assert folder.name.startswith("daily-dev-update.")


@pytest.fixture
def no_mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")


def test_trash_moves_into_the_freedesktop_trash_with_an_info_file(home, tmp_path, no_mac):
    victim = tmp_path / "work" / "dd-alpha"
    victim.mkdir(parents=True)
    (victim / "SKILL.md").write_text("x", encoding="utf-8")
    (tmp_path / "work" / "keep").write_text("y", encoding="utf-8")
    dest = trash(victim, home=home, use_commands=False)
    assert dest is not None
    assert dest == home / ".local" / "share" / "Trash" / "files" / "dd-alpha"
    assert (dest / "SKILL.md").read_text(encoding="utf-8") == "x"
    info = (dest.parent.parent / "info" / "dd-alpha.trashinfo").read_text(encoding="utf-8")
    assert f"Path={victim}" in info
    assert not victim.exists()
    assert (tmp_path / "work" / "keep").exists()


def test_trash_gives_a_second_copy_a_new_name(home, tmp_path, no_mac):
    for _ in range(2):
        (tmp_path / "f").write_text("x", encoding="utf-8")
        dest = trash(tmp_path / "f", home=home, use_commands=False)
    assert dest is not None
    assert dest.name == "f.2"


def test_trash_never_goes_inside_the_daily_dev_home(home, tmp_path, monkeypatch, no_mac):
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".daily-dev" / "share"))
    (tmp_path / "f").write_text("x", encoding="utf-8")
    with pytest.raises(TrashUnavailable, match="inside ~/.daily-dev"):
        trash(tmp_path / "f", home=home, use_commands=False)
    assert (tmp_path / "f").exists()


def test_trash_on_macos_uses_the_users_trash(home, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    (tmp_path / "f").write_text("x", encoding="utf-8")
    assert trash(tmp_path / "f", home=home, use_commands=False) == home / ".Trash" / "f"


def test_trash_across_file_systems_copies_compares_and_then_removes(home, tmp_path, monkeypatch, no_mac):
    def cross_device(self, _dest):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(Path, "rename", cross_device)
    victim = tmp_path / "skill"
    (victim / "sub").mkdir(parents=True)
    (victim / "sub" / "a").write_text("a", encoding="utf-8")
    (victim / "link").symlink_to("sub/a")
    dest = trash(victim, home=home, use_commands=False)
    assert dest is not None
    assert (dest / "sub" / "a").read_text(encoding="utf-8") == "a"
    assert (dest / "link").readlink() == Path("sub/a")
    assert not victim.exists()


def test_a_failed_copy_keeps_the_original(home, tmp_path, monkeypatch, no_mac):
    monkeypatch.setattr(Path, "rename", lambda *_: (_ for _ in ()).throw(OSError(errno.EXDEV, "x")))
    monkeypatch.setattr(files, "_same_tree", lambda *_: False)
    (tmp_path / "f").write_text("x", encoding="utf-8")
    with pytest.raises(TrashUnavailable, match="does not match"):
        trash(tmp_path / "f", home=home, use_commands=False)
    assert (tmp_path / "f").read_text(encoding="utf-8") == "x"
    assert not list((home / ".local" / "share" / "Trash" / "info").iterdir())


def test_trash_prefers_a_trash_command(home, tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gio").write_text(
        '#!/bin/sh\n[ "$1" = trash ] && [ "$2" = -- ] && /bin/rm -r -- "$3"\n', encoding="utf-8"
    )
    (bin_dir / "gio").chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    (tmp_path / "f").write_text("x", encoding="utf-8")
    assert trash(tmp_path / "f", home=home) is None
    assert not (tmp_path / "f").exists()


def test_trash_of_a_missing_path_does_nothing(home, tmp_path):
    assert trash(tmp_path / "missing", home=home) is None


def test_same_tree():
    here = Path(__file__).parent
    assert files._same_tree(here, here)
    assert not files._same_tree(here / "test_files.py", here / "test_target.py")


def test_a_rename_that_fails_for_another_reason_keeps_the_original(home, tmp_path, no_mac):
    folder = tmp_path / "locked"
    (folder / "skill").mkdir(parents=True)
    (folder / "skill" / "SKILL.md").write_text("x", encoding="utf-8")
    folder.chmod(0o555)
    try:
        with pytest.raises(TrashUnavailable, match="not writable"):
            trash(folder / "skill", home=home, use_commands=False)
    finally:
        folder.chmod(0o755)
    assert (folder / "skill" / "SKILL.md").read_text(encoding="utf-8") == "x"
    assert not list((home / ".local" / "share" / "Trash" / "info").iterdir())
    assert not list((home / ".local" / "share" / "Trash" / "files").iterdir())


def test_a_failed_cross_device_copy_leaves_no_partial_copy(home, tmp_path, monkeypatch, no_mac):
    monkeypatch.setattr(Path, "rename", lambda *_: (_ for _ in ()).throw(OSError(errno.EXDEV, "x")))

    def broken_copy(src, dest, **_):
        Path(dest).mkdir()
        (Path(dest) / "half").write_text("x", encoding="utf-8")
        raise OSError(errno.ENOSPC, "full")

    monkeypatch.setattr(files.shutil, "copytree", broken_copy)
    (tmp_path / "skill").mkdir()
    with pytest.raises(TrashUnavailable, match="full"):
        trash(tmp_path / "skill", home=home, use_commands=False)
    assert (tmp_path / "skill").is_dir()
    assert not list((home / ".local" / "share" / "Trash" / "files").iterdir())


def test_a_copy_whose_original_cannot_be_removed_keeps_its_info_file(home, tmp_path, monkeypatch, no_mac):
    monkeypatch.setattr(Path, "rename", lambda *_: (_ for _ in ()).throw(OSError(errno.EXDEV, "x")))
    real_remove = files._remove

    def remove(path):
        if path == tmp_path / "f":
            raise OSError(errno.EBUSY, "busy")
        real_remove(path)

    monkeypatch.setattr(files, "_remove", remove)
    (tmp_path / "f").write_text("x", encoding="utf-8")
    with pytest.raises(files.Stranded, match="is copied to"):
        trash(tmp_path / "f", home=home, use_commands=False)
    assert (home / ".local" / "share" / "Trash" / "info" / "f.trashinfo").exists()


def test_the_trash_is_private_and_reserves_names_exclusively(home, tmp_path, no_mac):
    info = home / ".local" / "share" / "Trash" / "info"
    info.mkdir(parents=True)
    (info / "f.trashinfo").write_text("orphan", encoding="utf-8")
    (tmp_path / "f").write_text("x", encoding="utf-8")
    dest = trash(tmp_path / "f", home=home, use_commands=False)
    assert dest is not None
    assert dest.name == "f.2"
    assert (info / "f.trashinfo").read_text(encoding="utf-8") == "orphan"
    assert (home / ".local" / "share" / "Trash" / "files").stat().st_mode & 0o777 == 0o700


def test_trash_handles_a_name_that_is_not_utf8(home, tmp_path, no_mac):
    name = os.fsdecode(b"caf\xe9")
    (tmp_path / name).write_text("x", encoding="utf-8")
    assert trash(tmp_path / name, home=home, use_commands=False) is not None
    info = (home / ".local" / "share" / "Trash" / "info" / f"{name}.trashinfo").read_text(encoding="utf-8")
    assert "caf%E9" in info


def test_same_tree_compares_every_name(tmp_path):
    for side in ("a", "b"):
        (tmp_path / side).mkdir()
    (tmp_path / "a" / ".git").mkdir()
    (tmp_path / "a" / "tags").write_text("x", encoding="utf-8")
    assert not files._same_tree(tmp_path / "a", tmp_path / "b")
