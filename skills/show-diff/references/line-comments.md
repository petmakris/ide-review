# show-diff — questions on a diff line

Read this when a message from webcompanion arrives whose first line is a
`WEBCOMPANION_*` banner for a `skill=show-diff` session, or when the user asks
about comments on a diff whose script output included a `WC_SID=` line. It
covers how a question reaches you, answering one on a line, and ending the
review. The rule in SKILL.md's "Never summarise the diff" still governs the
turn the diff opens; it does not reach an answer to a question the user asked.

## How a question reaches you

Nothing to arm: no watcher, no `Monitor`. The script named this session to the
daemon, which wakes it with a message each time a question is asked on a diff
line in VS Code. The message's first line is
`WEBCOMPANION_EVENT skill=show-diff sid=<sid> event_id=<id>`.
When the script printed `comments will not wake Claude: ...`, relay that line.

While this session is not running, the daemon keeps every question. After a
resume, run `webcompanion watch --kind show-diff --sid <sid>` with
`run_in_background: true`: it prints each question still queued, oldest first.

If the script's output had no `WC_SID=` line, `webcompanion` was
unreachable and the diff is open read-only.

## Mode D — answering a question on a diff line

A `WEBCOMPANION_DROPPED` banner, which only a watcher prints, means an event
went unanswered through every re-emit: tell the user plainly that a question
was dropped and ask them to re-ask it on the line, rather than trying to
reconstruct it.

1. **Parse the banner** for `sid` and `event_id`. Read the event with
   `webcompanion event --sid <sid> --event-id <event_id>`, never from the notification body,
   which may be truncated: `{"anchor": "<path>:<side>:<line>",
   "text": "<question>", "images": [...]}`.
2. **Read the diff.** The script printed `WC_STATE_DIR=<dir>` beside
   `WC_SID=` and wrote the diff it opened to `<dir>/diff.patch`; that
   directory does not change for the life of the session, so `Read` the patch
   from there if you kept the value.
3. **Read the session's `__meta__` item** — `{"checkout": ..., "base": ...,
   "head": ...}`, where `head` is a sha or the string `worktree`. `webcompanion`
   has no "get one item" CLI, so read it through
   the webcompanion package, which `ide-review-run python` runs under uv:

   ```bash
   ide-review-run python -c '
   import json
   from webcompanion import api as wc
   print(json.dumps(wc.get_items("<sid>", kind="show-diff")["__meta__"]["body"]))
   '
   ```

   Use `checkout` to `Read`/`Grep` surrounding source for context beyond the
   diff hunk. If you no longer have `WC_STATE_DIR`, the same three values
   rebuild the patch the script wrote: `git -C <checkout> diff --no-color
   <base>..<head>`, or `git -C <checkout> diff --no-color <base>` when `head`
   is `worktree`.
4. **Compose a short, code-aware answer** in markdown, 2-4 sentences
   typically, fenced code blocks for snippet suggestions. If you spot a real
   bug, flag it and suggest a fix as a code block — never modify the
   checkout itself, this is a read-only review view exactly like
   `ask_diff`.
5. **Write the answer to a file with `Write`, then post it** — never
   interpolate the answer into a shell command; it may contain backticks,
   quotes, or `$(...)`:

   ```bash
   ide-review-run python -c "
   import pathlib
   from webcompanion import api as wc
   wc.append_thread('<sid>', '<anchor>', pathlib.Path('<path-to-answer-file>').read_text(),
                    kind='show-diff', role='agent', source_event_id='<event_id>')
   "
   ```

   `source_event_id` makes a second delivery of the same event a no-op.
6. **Ack the event**, only after step 5 succeeds — an ack written before the
   reply lands would mark the question answered when it is not:

   ```bash
   webcompanion ack --sid <sid> --event-id <event_id>
   ```

## Ending the review

When the user indicates they're done reviewing this diff — "looks good,"
"thanks, that answers it," moving on to another diff or a different task —
end the session:

```bash
webcompanion end --sid <sid>
```

Nothing arrives after it: an end Claude makes itself sends no message.
