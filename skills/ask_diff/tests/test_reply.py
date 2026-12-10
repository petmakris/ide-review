"""A late answer goes where its question's line is now. A review is open, a question is asked, a commit resyncs the
review, and only then does Claude answer. The resync is the real one, against test_sync's stand-in for the daemon."""
from __future__ import annotations

import json
import time

import pytest

from skills.ask_diff import reply, sync
from skills.ask_diff.tests.test_sync import SAMPLE_GH_META, _FakeDaemon, _meta_items

SID = "s1"
NOW = int(time.time())
ASKED = "%020d-1-000001" % ((NOW - 60) * 10**9)  # a question of a minute ago


class Review:
    def __init__(self, tmp_path, monkeypatch):
        self.cwd, self.daemon, self.events = tmp_path, _FakeDaemon(), {}
        self.daemon.items[SID] = _meta_items()
        self.daemon.patch_all(monkeypatch)
        monkeypatch.setattr(sync.wc, "append_thread", self._append)
        monkeypatch.setattr(reply.wc, "all_sessions", lambda kind: [{"sid": SID, "cwd": str(tmp_path)}])
        monkeypatch.setattr(reply, "_event", lambda sid, event_id: self.events[event_id])
        monkeypatch.setattr(sync.diff_module, "fetch_pr_diff", lambda *a: ("diff", SAMPLE_GH_META))

    def _append(self, sid, anchor, text, **kw):
        """As the daemon does: a message written now carries this moment's time."""
        res = self.daemon.append_thread(sid, anchor, text, **kw)
        if res["appended"]:
            self.threads[anchor]["messages"][-1]["ts"] = NOW
        return res

    @property
    def threads(self):
        return self.daemon.threads.setdefault(SID, {})

    def file(self, *lines):
        (self.cwd / "a.py").write_text("\n".join(lines) + "\n")

    def thread(self, anchor, line, text="an older answer"):
        """A conversation from before the question."""
        self.threads[anchor] = {"anchor": anchor, "version": 1, "title": "About " + line, "anchor_text": line,
                                "messages": [{"text": text, "role": "agent", "ts": NOW - 600,
                                              "source_event_id": "old-" + line}]}

    def ask(self, anchor, line, event_id=ASKED):
        self.events[event_id] = {"anchor": anchor, "images": [], "text": json.dumps(
            {"v": 1, "anchor_text": line, "comment": "why?"})}

    def commit(self, *lines):
        self.file(*lines)
        assert sync.resync(SID, str(self.cwd))["ok"]

    def answer(self):
        return reply.reply(SID, ASKED, "A title", "the answer")

    def texts(self, anchor):
        return [m["text"] for m in self.threads[anchor]["messages"]]


@pytest.fixture
def review(tmp_path, monkeypatch):
    return Review(tmp_path, monkeypatch)


def test_a_late_answer_joins_its_thread_at_the_lines_new_place(review):
    review.file("one()", "two()")
    review.thread("a.py:R:2", "two()")
    review.ask("a.py:R:2", "    two()")
    review.commit("new()", "one()", "two()")
    assert review.answer() == {"anchor": "a.py:R:3", "appended": True}
    assert list(review.threads) == ["a.py:R:3"]
    assert review.texts("a.py:R:3") == ["an older answer", "the answer"]


def test_a_late_first_answer_goes_to_the_lines_new_place(review):
    review.ask("a.py:R:1-2", "one()")
    review.commit("new()", "one()", "two()")
    assert review.answer()["anchor"] == "a.py:R:2-3"
    assert review.threads["a.py:R:2-3"]["anchor_text"] == "one()"


def test_a_late_answer_stays_out_of_the_conversation_that_moved_onto_its_old_line(review):
    review.file("one()", "two()")
    review.thread("a.py:R:1", "one()")
    review.ask("a.py:R:2", "two()")
    review.commit("new()", "one()", "two()")
    assert review.answer()["anchor"] == "a.py:R:3"
    assert review.texts("a.py:R:2") == ["an older answer"]


@pytest.mark.parametrize("line", ["two()", ""])
def test_an_answer_whose_line_is_gone_or_unknown_is_not_put_in_the_conversation_that_moved_there(review, line):
    review.file("one()", "two()")
    review.thread("a.py:R:1", "one()")
    review.ask("a.py:R:2", line)
    review.commit("new()", "one()")
    assert review.answer() == {"anchor": "a.py:R:2", "appended": False, "occupied_by": "About one()"}
    assert review.texts("a.py:R:2") == ["an older answer"]


def test_an_answer_is_not_put_in_a_conversation_that_holds_the_lines_new_place(review):
    review.file("one()", "two()", "three()")
    review.thread("a.py:R:3", "three()")
    review.ask("a.py:R:2", "two()")
    review.commit("new()", "one()", "two()")  # three() is gone: its thread stays at line 3
    assert review.answer()["occupied_by"] == "About three()"
    assert review.texts("a.py:R:3") == ["an older answer"]


def test_an_answer_whose_line_is_gone_goes_where_it_was_asked(review):
    review.ask("a.py:R:2", "two()")
    review.commit("one()")
    assert review.answer() == {"anchor": "a.py:R:2", "appended": True}


def test_a_thread_that_could_not_move_keeps_its_own_answer(review):
    review.file("one()", "two()")
    review.thread("a.py:R:1", "one()")
    review.thread("a.py:R:2", "two()")
    review.ask("a.py:R:1", "one()")
    review.commit("two()", "one()")  # they swapped places: both threads stay
    assert review.answer()["anchor"] == "a.py:R:1"
    assert review.texts("a.py:R:1") == ["an older answer", "the answer"]


def test_without_a_resync_an_answer_goes_where_it_was_asked(review):
    # The working tree moved but the review did not. And a thread the user asked in is theirs, though its line changed.
    review.file("new()", "one()")
    review.ask("a.py:R:1", "one()")
    assert review.answer()["anchor"] == "a.py:R:1"
    review.threads.clear()
    review.thread("a.py:R:1", "gone()")
    assert review.answer() == {"anchor": "a.py:R:1", "appended": True}


@pytest.mark.parametrize("anchor", ["__general__", "a.py:L:1"])
def test_a_question_on_no_line_of_the_working_tree_does_not_move(review, anchor):
    review.ask(anchor, "one()")
    review.commit("new()", "one()")
    assert review.answer() == {"anchor": anchor, "appended": True}


def test_two_questions_on_one_line_share_its_thread(review):
    review.ask("a.py:R:1", "one()", event_id="other")
    review.ask("a.py:R:1", "one()")
    review.file("one()")
    reply.wc.append_thread(SID, "a.py:R:1", "first", kind="k", source_event_id="other", anchor_text="one()")
    review.answer()
    assert review.texts("a.py:R:1") == ["first", "the answer"]


def test_an_event_delivered_again_is_answered_once_though_its_thread_moved(review):
    review.ask("a.py:R:1", "")  # its line's text is unknown, so it cannot be found again
    review.threads["a.py:R:9"] = {"messages": [{"text": "x", "ts": NOW, "source_event_id": ASKED}]}
    assert review.answer() == {"anchor": "a.py:R:9", "appended": False}
    assert list(review.threads) == ["a.py:R:9"]


def test_an_answer_waits_for_a_resync_to_end(review):
    import fcntl, hashlib, os, tempfile
    from pathlib import Path
    review.ask("a.py:R:1", "one()")
    review.file("one()")
    held = []

    def append(*a, **kw):
        path = Path(tempfile.gettempdir()) / ("ide-review-sync-%d-%s.lock" % (
            os.getuid(), hashlib.sha1(str(review.cwd).encode()).hexdigest()[:16]))
        with open(path, "r+") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                held.append(True)
    reply.wc.append_thread = append  # put back by the fixture's monkeypatch
    review.answer()
    assert held == [True]


def test_the_command_says_by_its_exit_code_whether_the_answer_was_written(review, tmp_path, capsys):
    (tmp_path / "answer.md").write_text("it's `fine` — ναι")
    args = ["--sid", SID, "--event-id", ASKED, "--title", "T", "--file", str(tmp_path / "answer.md")]
    review.file("one()", "two()")
    review.ask("a.py:R:1", "one()")
    assert reply.main(args) == 0
    assert review.texts("a.py:R:1") == ["it's `fine` — ναι"]

    review.threads.clear()
    review.thread("a.py:R:1", "one()")
    review.ask("a.py:R:2", "gone()")
    review.commit("new()", "one()")
    capsys.readouterr()
    assert reply.main(args) == 3
    assert json.loads(capsys.readouterr().out)["occupied_by"] == "About one()"

    assert reply.main(args[:-1] + [str(tmp_path / "none.md")]) == 1


@pytest.mark.parametrize("text, line", [
    ('{"v": 1, "anchor_text": "x = 1", "comment": "why?"}', "x = 1"), ('{"v": 2, "anchor_text": "x"}', ""),
    ('{"v": 1, "anchor_text": null}', ""), ("why?", ""), ("[1]", "")])
def test_the_questions_line(text, line):
    assert reply.question_line(text) == line


def test_the_guide_answers_through_the_command():
    from pathlib import Path
    guide = (Path(reply.__file__).parent / "references" / "handling-events.md").read_text()
    assert "ide-review-run ask_diff.reply --sid" in guide
    assert "wc.append_thread(" not in guide
