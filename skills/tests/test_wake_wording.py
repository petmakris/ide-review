"""The skills webcompanion wakes describe the wake as webcompanion sends it since 7 December 2026: a message whose
first line is `WEBCOMPANION_EVENT skill=... sid=... event_id=...`, acked with `webcompanion ack` only. Fleet's
messaging is gone, so no skill may tell a session to run `fleet ack`, `fleet join` or `fleet name`, or expect a
`Fleet tell <n>` line."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WOKEN = ["skills/walkthrough/SKILL.md", "skills/ask_diff/SKILL.md", "skills/walkthrough/references/handling-events.md",
         "skills/ask_diff/references/handling-events.md", "skills/show-diff/SKILL.md",
         "skills/show-diff/references/line-comments.md"]


def read(rel):
    with open(os.path.join(ROOT, rel)) as f:
        return f.read()


def test_no_woken_skill_names_a_removed_fleet_verb_or_the_old_first_line():
    for rel in WOKEN:
        text = read(rel)
        for gone in (r"fleet ack", r"fleet join", r"fleet name", r"Fleet tell", r"fleet message"):
            assert not re.search(gone, text), (rel, gone)


def test_each_woken_skill_gives_the_first_line_webcompanion_sends():
    for rel, kind in (("skills/walkthrough/SKILL.md", "walkthrough"), ("skills/ask_diff/SKILL.md", "interactive-review"),
                      ("skills/show-diff/references/line-comments.md", "show-diff")):
        assert re.search(r"`WEBCOMPANION_EVENT skill=%s sid=<sid>\s+event_id=<id>`" % re.escape(kind), read(rel)), rel


def test_no_woken_skill_arms_a_watcher():
    # A Monitor dies after 30 minutes at most, and the questions after that reach nobody.
    for rel in WOKEN:
        text = re.sub(r"\s+", " ", read(rel))
        assert not re.search(r"Monitor: command|[Aa]rm (a|the) watcher", text), rel


def test_show_diff_names_its_session_to_the_daemon_and_marks_each_reply():
    # `webcompanion push` names no Claude session, so the script does. A reply marked with its event is stored once,
    # however often the event is delivered.
    assert "wake_to(" in read("skills/show-diff/show-diff.sh")
    assert "source_event_id='<event_id>'" in read("skills/show-diff/references/line-comments.md")
