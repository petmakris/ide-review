"""Put Claude's answer on the line its question is about, also when a commit moved that line first.

A question's event names the line as it was when it was asked. When a git hook resyncs the review before the answer
comes (`sync.py`), the line and its thread sit at another anchor, and another thread may sit at the old one. So the
place is worked out here, when the answer is written, from the line's text that the question carries. Nothing about
the move is stored.

An answer is never written into another conversation: then nothing is appended, the JSON says whose line it is, and
the exit code is 3.

Usage:
    ide-review-run ask_diff.reply --sid <sid> --event-id <event_id> --title <headline> --file <answer.md>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from webcompanion import api as wc
from skills.ask_diff import sync
from skills.ask_diff.push import KIND, META_ANCHOR

EXIT_OCCUPIED = 3


def _event(sid: str, event_id: str) -> dict:
    try:
        done = subprocess.run(["webcompanion", "event", "--sid", sid, "--event-id", event_id],
                              capture_output=True, text=True, encoding="utf-8")
    except OSError as e:
        raise ValueError(f"could not read the event: {e}") from e
    if done.returncode:
        raise ValueError(done.stderr.strip() or "could not read the event")
    return json.loads(done.stdout)


def question_line(text: str) -> str:
    """The text of the line the question was asked on, "" when the question does not say."""
    try:
        envelope = json.loads(text)
    except ValueError:
        return ""
    if not isinstance(envelope, dict) or envelope.get("v") != 1:
        return ""
    line = envelope.get("anchor_text")
    return line if isinstance(line, str) else ""


def _asked_at(event_id: str) -> int:
    """The second the question was asked: an event id starts with the clock's nanoseconds."""
    return int(event_id.split("-")[0]) // 10**9


def place(anchor: str, line_text: str, event_id: str, threads: dict, fetched_at: int,
          cwd: str) -> tuple[str, dict | None]:
    """Where the answer goes, and the other conversation that already sits there (None when the place is free or holds
    the question's own thread)."""
    parsed = sync._parse_anchor(anchor)
    if parsed is None:
        return anchor, None  # a question on the whole PR
    path, side, start, end = parsed
    text = line_text.strip()
    asked_at = _asked_at(event_id)

    here = threads.get(anchor)
    target = anchor
    if text and not (here and (here.get("anchor_text") or "").strip() == text):
        # Only a resync moves a line of the review, and it stamps `fetched_at`. Before one, the anchor is the line the
        # user sees, whatever the working tree holds.
        if side == "R" and fetched_at >= asked_at:
            target = sync.moved_anchor(sync._file_reader(cwd)(path), path, side, start, end, line_text)

    there = threads.get(target)
    if there is None:
        return target, None
    theirs = (there.get("anchor_text") or "").strip()
    if target != anchor:
        return target, (None if theirs == text else there)
    # A thread that was here when the question was asked is the one the user asked in. One that a resync moved here
    # since has only newer messages, because a move writes each message again. One without its line's text never moves.
    moved_in = all(int(m.get("ts") or 0) >= asked_at for m in there.get("messages", []))
    return target, (there if theirs and theirs != text and moved_in else None)


def reply(sid: str, event_id: str, title: str, answer: str) -> dict:
    event = _event(sid, event_id)
    anchor, line_text = event["anchor"], question_line(event["text"])
    cwd = next((r.get("cwd") for r in wc.all_sessions(KIND) if sid in (r.get("sid"), r.get("slug"))), None)
    if not cwd:
        raise ValueError(f"no review {sid}")
    # Not in the middle of a resync, which would carry on from the threads it read before this answer.
    with sync.resync_lock(cwd):
        threads = wc.get_threads(sid, kind=KIND)
        for at, thread in threads.items():
            if event_id in sync._source_event_ids(thread):
                return {"anchor": at, "appended": False}  # answered before; the thread may have moved since
        meta = wc.get_items(sid, kind=KIND).get(META_ANCHOR, {}).get("body", {})
        target, other = place(anchor, line_text, event_id, threads, int(meta.get("fetched_at") or 0), cwd)
        if other is not None:
            return {"anchor": target, "appended": False, "occupied_by": other.get("title") or target}
        wc.append_thread(sid, target, answer, kind=KIND, role=sync.DEFAULT_ROLE, source_event_id=event_id,
                         title=title, anchor_text=line_text or None)
    return {"anchor": target, "appended": True}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="skills.ask_diff.reply")
    ap.add_argument("--sid", required=True)
    ap.add_argument("--event-id", required=True, dest="event_id")
    ap.add_argument("--title", required=True, help="the thread's short headline")
    ap.add_argument("--file", required=True, help="the file that holds the markdown answer")
    a = ap.parse_args(argv)
    try:
        answer = Path(a.file).read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        print(f"ask_diff reply: {e}", file=sys.stderr)
        return 1
    res, rc = wc.run_cli("ask_diff reply", reply, a.sid, a.event_id, a.title, answer, also=(ValueError,))
    if rc:
        return rc
    print(json.dumps(res, ensure_ascii=False))
    return EXIT_OCCUPIED if "occupied_by" in res else 0


if __name__ == "__main__":
    sys.exit(main())
