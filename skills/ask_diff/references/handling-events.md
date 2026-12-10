# ask-diff — handling an event

Read this when a message from webcompanion arrives whose first line names
one of the `WEBCOMPANION_*` banners for an `interactive-review` session
(`WEBCOMPANION_EVENT ...`) — every wake-up
after the session is open lands here. A watcher, when one runs, prints the same
banners.

## `WEBCOMPANION_EVENT`

1. **Parse the banner:** extract `sid`, `event_id`.
2. **Read the event** with `webcompanion event --sid <sid> --event-id <event_id>`, never from the
   notification body, which may be truncated — the daemon
   stores exactly `{anchor, text, images}` (there is no `type` field on the
   wire; the daemon's `_submit` handler keeps only these three keys from
   whatever was posted):
   - `anchor` — `<path>:<L|R>:<line>` or `<path>:<L|R>:<start>-<end>`, or
     `__general__` for a whole-PR comment.
   - `text` — a plain string, but it may itself be JSON encoding one of two
     structured envelopes. Check in this order, since a plain user comment
     can never legally match either:
     1. `json.loads(text)` succeeds, the result is a dict, and it has
        `"event_kind": "anchor_orphaned"` — this did **not** come from a
        user question. It is `sync.py`'s own notification that a git hook
        just ran and this anchor could not be kept live: `{"event_kind":
        "anchor_orphaned", "thread_title": "<...>", "old_anchor_text":
        "<...>", "reason": "stale" | "collision" | "cycle",
        "attempted_anchor": "<present when reason is "collision" or
        "cycle">"}`. Handle it per [orphaned-anchors.md](orphaned-anchors.md),
        not as a question.
     2. Otherwise, `json.loads(text)` succeeds, the result is a dict, and it
        has a `"v"` key — this is `ReviewSessionClient.postComment`'s
        anchor-text envelope: `{"v": 1, "anchor_text": "<line text at
        submit time, or "">", "comment": "<the user's actual question>"}`.
        Check `v == 1` (the only version this skill's parser knows); if
        `v` is anything else, don't guess at unfamiliar fields — fall back
        to treating the raw `text` string as the comment, with no
        `anchor_text`. On a recognized `v == 1`, the real question is
        `envelope["comment"]`, and `envelope["anchor_text"]` is the
        reviewed line's own text at the moment the user submitted (may be
        `""`).
     3. Otherwise (not JSON, or JSON without `event_kind`/`v`) — `text` is
        the comment verbatim, with no `anchor_text`.
   - `images` — `[{token, path}]`. `Read` each `path` before composing your
     answer if non-empty.

## Composing an answer (a real question)

1. Fetch the diff and PR metadata once per turn if you don't already have
   them cached:
   ```bash
   ide-review-run python -c "
   from webcompanion import api as wc
   items = wc.get_items('<sid>', kind='interactive-review')
   print(items['__diff__']['body'])
   "
   ```
   For specific-line anchors, narrow to the relevant hunk. For `__general__`,
   scan the whole diff.
2. **Read other open threads as background context.**
   `webcompanion_client.get_threads(sid, kind="interactive-review")` returns
   every anchor's thread. Skim them. A question the user asked on
   `Foo.java:42` may sharpen what you say about `Bar.java:113`, and vice
   versa. These threads are READ-ONLY input — they inform your synthesis on
   the active anchor; never write into another anchor's thread.
3. Use `Read`, `Grep`, `Glob` to pull in surrounding source context if the
   diff alone isn't enough.
4. Write a short, code-aware answer in markdown: 2–4 sentences typically.
   Fenced code blocks for snippet suggestions. Shape it by
   [response-style.md](response-style.md) — the IDE renders a verdict quote,
   `####` labels and later quotes specially, and every reply carries a title.
5. If you spot a real bug, flag it and suggest a fix as a code block. **Do
   not modify the diff.**
6. Avoid hedging. If you genuinely need more context, say so concretely
   ("I'd need to see how `foo()` is called elsewhere") — don't ramble.

## Appending the reply and acknowledging

Write the answer to a scratch file with `Write`, then let the skill's own command put it in the thread. It reads the
event itself, so the anchor is never typed into a shell command:

```bash
ide-review-run ask_diff.reply --sid "<sid>" --event-id "<event_id>" --title "<short headline>" --file <answer.md>
```

A commit may have moved the line since the question was asked. The command finds the line again by its text and puts
the answer there, and it never writes into another conversation. Do not append with `append_thread` yourself. By how
it ends:

- **Exit 0:** the answer is in the thread. Acknowledge the event.
- **Exit 3:** another conversation sits on that line now (`anchor`, `occupied_by` in the JSON), so nothing was
  written. Tell the user in terminal: **"Your question on `<old anchor>` could not be answered on its line, because
  `<occupied_by>` sits there now. The answer:"**, followed by the whole answer. Then acknowledge the event.
- **Anything else:** nothing was written. Do not acknowledge: the event is sent again, and acking would lose the
  question.

```bash
webcompanion ack --sid "<sid>" --event-id "<event_id>"
```

There is nothing else to ack. **End your turn. No terminal output**, except after exit 3.

## `WEBCOMPANION_FINISHED`

The user ended the session in the IDE (End review). An end Claude makes with
`webcompanion end` sends no message. Ack in terminal: *"Review session for
`<title>` closed."*

## `WEBCOMPANION_CANCELLED`

The user cancelled the session in the IDE. Ack in terminal: *"Review session for
`<title>` cancelled."*

## `WEBCOMPANION_DROPPED`

Only a watcher prints this: an event went unanswered through every re-emit. Tell the user plainly: *"A review question
went unanswered and was dropped — please re-ask it on the line."*

## Re-apply safety

If a message is sent again (after a resume) for an event you've already
handled, `ask_diff.reply` finds the answer in its thread and writes nothing.
Process the event normally each time.
