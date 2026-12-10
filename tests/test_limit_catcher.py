import json
import os
import time
from datetime import datetime, timedelta, timezone

from smartswap import limit_catcher


def line(text="You've hit your session limit · resets 4pm (Asia/Amman)", at=None, error="rate_limit", kind="assistant"):
    at = at or datetime.now(timezone.utc)
    return json.dumps({
        "type": kind, "isApiErrorMessage": True, "error": error, "apiErrorStatus": 429,
        "timestamp": at.isoformat().replace("+00:00", "Z"),
        "message": {"content": [{"type": "text", "text": text}]},
    }) + "\n"


def test_reads_a_limit_line_and_its_reason():
    hit = limit_catcher.hit_in(line().encode())
    assert hit.reason() == "hit its session limit"
    assert limit_catcher.hit_in(line("You've reached your Fable limit. /model").encode()).reason() == "hit its Fable limit"
    assert limit_catcher.hit_in(line("You're out of usage credits.").encode()).reason() == "hit a usage limit"


def test_other_lines_are_not_hits():
    assert limit_catcher.hit_in(line(error="server_error").encode()) is None
    assert limit_catcher.hit_in(line(kind="user").encode()) is None
    assert limit_catcher.hit_in(b'{"type":"assistant","message":"rate_limit"}') is None
    assert limit_catcher.hit_in(b"not json rate_limit") is None


def test_watcher_reports_only_new_fresh_lines(tmp_path):
    session = tmp_path / "project" / "s.jsonl"
    session.parent.mkdir()
    session.write_text(line())  # there before Smart-Swap started: old news
    watcher = limit_catcher.Watcher(tmp_path)
    now = time.time()
    assert watcher.poll(now) == []
    assert watcher.poll(now + 3) == []
    with session.open("a") as f:
        f.write(line(at=datetime.now(timezone.utc) - timedelta(minutes=10)))  # added now, but stale
        f.write('{"type":"user"}\n')
    assert watcher.poll(now + 6) == []
    with session.open("a") as f:
        f.write(line())
        f.write(line()[:20])  # half written: waits for the rest
    assert len(watcher.poll(now + 9)) == 1
    assert watcher.poll(now + 12) == []


def test_a_new_session_is_read_from_its_start(tmp_path):
    (tmp_path / "project").mkdir()
    watcher = limit_catcher.Watcher(tmp_path)
    now = time.time()
    watcher.poll(now - 1)
    (tmp_path / "project" / "new.jsonl").write_text(line())
    assert len(watcher.poll(now + limit_catcher.FULL_SCAN_SECONDS)) == 1


def test_a_quiet_file_stops_being_checked(tmp_path):
    session = tmp_path / "project" / "old.jsonl"
    session.parent.mkdir()
    session.write_text("{}\n")
    old = time.time() - limit_catcher.HOT_SECONDS - 60
    os.utime(session, (old, old))
    watcher = limit_catcher.Watcher(tmp_path)
    watcher.poll(time.time())
    assert session not in watcher.hot
