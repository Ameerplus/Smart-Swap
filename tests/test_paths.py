from smartswap import paths


def test_paths_follow_home_at_call_time(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "other"))
    assert paths.claude_json() == tmp_path / "other" / ".claude.json"
    assert paths.data_dir() == tmp_path / "other" / "Library" / "Application Support" / "Smart-Swap"


def test_data_dir_is_private():
    created = paths.ensure_data_dir()
    assert created.is_dir()
    assert created.stat().st_mode & 0o777 == 0o700
    assert paths.accounts_file().parent == created
    assert paths.settings_file().parent == created
    assert paths.lock_file().parent == created
