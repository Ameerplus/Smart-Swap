from datetime import datetime, timedelta, timezone

from smartswap import history, paths

AT = datetime(2026, 12, 9, 11, 26, tzinfo=timezone.utc)


def test_empty_at_first():
    assert history.load() == []


def test_newest_first_and_capped():
    for i in range(history.KEEP + 5):
        history.record(1, 2, AT + timedelta(minutes=i))
    entries = history.load()
    assert len(entries) == history.KEEP
    assert entries[0].at == AT + timedelta(minutes=history.KEEP + 4)
    assert history.history_file().stat().st_mode & 0o777 == 0o600


def test_text_uses_numbers_and_local_time():
    entry = history.Entry(3, 1, AT)
    assert entry.text() == f"3 → 1   {AT.astimezone().strftime('%Y-%m-%d %H:%M')}"
    assert history.Entry(None, 2, AT).text().startswith("? → 2")


def test_damaged_file_reads_as_empty():
    paths.ensure_data_dir()
    history.history_file().write_text("{not json")
    assert history.load() == []
    history.history_file().write_text('[{"to": "x"}, {"from": 1, "to": 2, "at": "2026-12-09T11:26:00+00:00"}]')
    assert [e.to_number for e in history.load()] == [2]
