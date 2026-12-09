import json
import time

from smartswap import paths, token_stats


def write_session(rows):
    folder = paths.home() / ".claude" / "projects" / "-Users-me-proj"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")


def prompt(ts, text="hi"):
    return {"type": "user", "timestamp": ts, "cwd": "/Users/me/proj", "message": {"role": "user", "content": text}}


def reply(mid, i, o, cr=0):
    usage = {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr, "cache_creation_input_tokens": 0}
    return {"type": "assistant", "message": {"id": mid, "usage": usage}}


def iso(seconds_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - seconds_ago))


def test_counts_each_reply_once_and_groups_by_prompt():
    write_session([
        prompt(iso(600)),
        reply("m1", 10, 5, cr=100), reply("m1", 10, 5, cr=100),  # one reply on two lines
        {"type": "user", "message": {"content": [{"type": "tool_result"}]}},  # not a typed prompt
        reply("m2", 1, 2),
        prompt(iso(60)), reply("m3", 3, 4),
    ])
    prompts = token_stats.recent(1)
    assert [(p.sent, p.received, p.project) for p in prompts] == [(111, 7, "proj"), (3, 4, "proj")]


def test_old_prompts_are_left_out_and_report_reads_well():
    write_session([prompt(iso(3 * 3600)), reply("old", 9, 9), prompt(iso(30)), reply("new", 1_500_000, 2_000)])
    lines = token_stats.report(1)
    assert lines[0] == "Last hour: 1 prompts, sent 1.5M, received 2k tokens."
    assert "proj" in lines[1]
    assert token_stats.report(1, now=time.time() + 10 * 3600) == ["No prompts in the last hour."]
