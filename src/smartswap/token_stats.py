"""Tokens sent and received per prompt, from Claude Code's transcripts on this Mac.

Claude Code 2.1.332 writes one JSON line per event to
`~/.claude/projects/<folder>/<session>.jsonl`. A prompt starts at a `user` line
whose message content is text the person typed. Every `assistant` line until
the next such prompt belongs to it. One reply can span several lines with the
same message id, so each id is counted once. Sent counts input, cache-write
and cache-read tokens; received counts output tokens.
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import paths


@dataclass
class Prompt:
    at: datetime
    project: str
    sent: int = 0
    received: int = 0


def _when(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def _sent(usage: dict) -> int:
    return sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def prompts_in(file: Path) -> list[Prompt]:
    found: list[Prompt] = []
    seen: set[str] = set()
    current: Prompt | None = None
    try:
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        message = row.get("message") if isinstance(row, dict) else None
        if not isinstance(message, dict):
            continue
        if row.get("type") == "user" and isinstance(message.get("content"), str) and not row.get("isSidechain"):
            at = _when(row.get("timestamp"))
            if at is not None:
                current = Prompt(at, Path(row.get("cwd") or file.parent.name).name)
                found.append(current)
        elif row.get("type") == "assistant" and current is not None:
            key = message.get("id") or row.get("requestId") or row.get("uuid")
            usage = message.get("usage")
            if key in seen or not isinstance(usage, dict):
                continue
            seen.add(key)
            current.sent += _sent(usage)
            current.received += int(usage.get("output_tokens") or 0)
    return found


def recent(hours: float, now: float | None = None) -> list[Prompt]:
    """Prompts from the last `hours`, oldest first."""
    now = time.time() if now is None else now
    since = now - hours * 3600
    root = paths.home() / ".claude" / "projects"
    prompts = []
    for file in root.glob("*/*.jsonl") if root.exists() else []:
        try:
            if file.stat().st_mtime < since:
                continue
        except OSError:
            continue
        prompts.extend(p for p in prompts_in(file) if p.at.timestamp() >= since)
    return sorted(prompts, key=lambda p: p.at)


def short(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


def report(hours: float, limit: int = 20, now: float | None = None) -> list[str]:
    prompts = recent(hours, now)
    span = "hour" if hours == 1 else f"{hours:g} hours"
    if not prompts:
        return [f"No prompts in the last {span}."]
    sent, received = sum(p.sent for p in prompts), sum(p.received for p in prompts)
    lines = [f"Last {span}: {len(prompts)} prompts, sent {short(sent)}, received {short(received)} tokens."]
    shown = prompts[-limit:]
    if len(prompts) > len(shown):
        lines.append(f"The newest {len(shown)}:")
    for p in shown:
        when = p.at.astimezone().strftime("%m-%d %H:%M")
        lines.append(f"  {when}  {p.project[:24]:<24}  sent {short(p.sent):>6}  received {short(p.received):>6}")
    return lines
