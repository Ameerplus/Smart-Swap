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


def test_text_uses_names_reason_and_local_time():
    entry = history.Entry(3, 1, AT, "5-hour reached 91%", history.AUTO)
    local = AT.astimezone()
    assert entry.text({3: "Work", 1: "Personal"}, now=AT) == f"{local:%H:%M}  Work → Personal  ·  5-hour reached 91%"
    assert history.Entry(None, 2, AT).text(now=AT) == f"{local:%H:%M}  ? → 2"
    assert history.Entry(3, 1, AT).text(now=AT + timedelta(days=3)).startswith(local.strftime("%b %-d, "))


def test_reason_and_kind_are_kept():
    history.record(1, 2, AT, "5-hour reached 91%", history.AUTO)
    entry = history.load()[0]
    assert (entry.reason, entry.kind) == ("5-hour reached 91%", history.AUTO)


def test_kept_you_working_counts_this_weeks_automatic_switches():
    entries = [
        history.Entry(1, 2, AT, kind=history.AUTO),
        history.Entry(2, 1, AT - timedelta(days=2), kind=history.LIMIT),
        history.Entry(1, 2, AT - timedelta(days=1)),  # chosen by hand
        history.Entry(2, 1, AT - timedelta(days=8), kind=history.AUTO),  # too old
    ]
    assert history.kept_you_working(entries, AT) == 2
    assert history.kept_text(2) == "Kept you working 2 times this week"
    assert history.kept_text(1) == "Kept you working once this week"
    assert history.kept_text(0) == ""


def test_damaged_file_reads_as_empty():
    paths.ensure_data_dir()
    history.history_file().write_text("{not json")
    assert history.load() == []
    history.history_file().write_text('[{"to": "x"}, {"from": 1, "to": 2, "at": "2026-12-09T11:26:00+00:00"}]')
    assert [e.to_number for e in history.load()] == [2]
