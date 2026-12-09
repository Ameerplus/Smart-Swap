import json
import os

import pytest

from smartswap.files import read_json, write_json_atomic, write_text_atomic


@pytest.fixture
def folder(tmp_path):
    """A folder of its own, away from the temporary home."""
    path = tmp_path / "files"
    path.mkdir()
    return path


def test_read_missing_returns_default(folder):
    assert read_json(folder / "nope.json", default={"a": 1}) == {"a": 1}


def test_atomic_write_sets_mode_and_content(folder):
    target = folder / "data.json"
    write_json_atomic(target, {"b": [1, 2]})
    assert json.loads(target.read_text()) == {"b": [1, 2]}
    assert target.stat().st_mode & 0o777 == 0o600


def test_atomic_write_leaves_no_temp_files(folder):
    target = folder / "x.txt"
    write_text_atomic(target, "one")
    write_text_atomic(target, "two", mode=0o644)
    assert target.read_text() == "two"
    assert target.stat().st_mode & 0o777 == 0o644
    assert os.listdir(folder) == ["x.txt"]


def test_failed_write_keeps_old_file(folder, monkeypatch):
    target = folder / "keep.txt"
    target.write_text("original")

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(OSError):
        write_text_atomic(target, "new")
    assert target.read_text() == "original"
    assert os.listdir(folder) == ["keep.txt"]
