"""Notice when Claude Code hits a usage limit, so Smart-Swap can switch at once.

Claude Code writes every session to a file under ~/.claude/projects. When an
account hits a limit, it adds an assistant line marked `"error":
"rate_limit"` with a message such as "You've hit your session limit · resets
4pm". `Watcher` reads only what was added to those files since it last
looked: recently written files every few seconds, and every file once a
minute, so the many old sessions cost almost nothing.

Only the error marker, the time and the message are read. Nothing is written.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from . import paths

HOT_SECONDS = 15 * 60  # a file written this recently is checked every poll
FULL_SCAN_SECONDS = 60
FRESH_SECONDS = 5 * 60  # older limit lines are history, not news
READ_LIMIT = 4 * 1024 * 1024  # never read more than this from one file at once


@dataclass
class Hit:
    at: datetime
    text: str  # Claude Code's own message

    def reason(self) -> str:
        """For example `hit its session limit`, from Claude Code's message."""
        found = re.search(r"(?:hit|reached) your (.+?) limit", self.text)
        return f"hit its {found.group(1)} limit" if found else "hit a usage limit"


def hit_in(line: bytes) -> Hit | None:
    """The limit hit a session line records, if it is one."""
    if b'"rate_limit"' not in line:  # cheap check before parsing
        return None
    try:
        data = json.loads(line)
        at = datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if data.get("type") != "assistant" or not data.get("isApiErrorMessage") or data.get("error") != "rate_limit":
        return None
    content = (data.get("message") or {}).get("content")
    parts = content if isinstance(content, list) else []
    text = " ".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    return Hit(at, text)


class Watcher:
    def __init__(self, root: Path | None = None):
        self.root = root or paths.claude_projects()
        self.sizes: dict[Path, int] = {}  # how far each file has been read
        self.hot: set[Path] = set()
        self.started: float | None = None
        self.last_full = 0.0

    def poll(self, now: float) -> list[Hit]:
        """Limit hits written since the last poll, no older than FRESH_SECONDS.
        The first poll only notes where each file ends."""
        if self.started is None:
            self.started = now
            self._full_scan(now, first=True)
            return []
        if now - self.last_full >= FULL_SCAN_SECONDS:
            self._full_scan(now)
        hits = []
        for path in list(self.hot):
            hits += self._read_new(path, now)
        cutoff = datetime.fromtimestamp(now).astimezone() - timedelta(seconds=FRESH_SECONDS)
        return [h for h in hits if h.at >= cutoff]

    def _full_scan(self, now: float, first: bool = False) -> None:
        self.last_full = now
        try:
            files = list(self.root.glob("*/*.jsonl"))
        except OSError:
            return
        for path in files:
            try:
                stat = path.stat()
            except OSError:
                continue
            if path not in self.sizes:
                # A session that started after Smart-Swap did is read from its start.
                new = not first and stat.st_birthtime >= (self.started or now)
                self.sizes[path] = 0 if new else stat.st_size
            if now - stat.st_mtime <= HOT_SECONDS:
                self.hot.add(path)
            else:
                self.hot.discard(path)

    def _read_new(self, path: Path, now: float) -> list[Hit]:
        start = self.sizes.get(path, 0)
        try:
            size = path.stat().st_size
            if size < start:  # rewritten: start again from its end
                self.sizes[path] = size
                return []
            if size == start:
                return []
            with path.open("rb") as handle:
                handle.seek(start)
                chunk = handle.read(min(size - start, READ_LIMIT))
        except OSError:
            self.hot.discard(path)
            return []
        end = chunk.rfind(b"\n")
        if end < 0:
            return []  # a line still being written
        self.sizes[path] = start + end + 1
        return [hit for line in chunk[: end + 1].splitlines() if (hit := hit_in(line))]
