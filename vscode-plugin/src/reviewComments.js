// Makes every line of an open diff askable, via a vscode.CommentController.
//
// `vscode` itself is only resolvable inside a running extension host, so the
// one piece of real logic here -- turning a clicked (uri, range) into a
// path:side:line anchor -- is a small pure function, exported separately
// from the vscode.CommentController wiring that calls it, so it is testable
// without a running extension host at all.

// Turns a document + 0-based line into this session's <path>:<side>:<line>
// anchor, or null when the document isn't part of the diff currently open.
// Kept separate from the vscode.CommentController wiring below so it is
// testable without a running extension host.
function anchorFor(files, { gitPath, ref, live = false }, line, { worktree = false } = {}) {
  const at = (file, side) => `${file.name}:${side}:${line + 1}`; // anchors are 1-based, VS Code ranges are 0-based
  const file = files.find((f) => f.name === gitPath);
  if (file) {
    // A file on disk is always the modified side. Asked first: an added file's original ref is
    // '' too, so by its ref alone it would read as its own empty left pane.
    if (live) return at(file, 'R');
    // originalRef/modifiedRef comparisons run before the worktree fallback: an added file has
    // originalRef === '' (no base blob), so checking `worktree && !ref` first would mis-side
    // that empty left pane as R.
    if (ref === file.originalRef && (file.oldName || file.name) === gitPath) return at(file, 'L');
    if (ref === file.modifiedRef) return at(file, 'R');
    if (worktree && !ref) return at(file, 'R');
  }
  // The left side of a renamed file carries its old name; the anchor carries the new one,
  // which no other file of the diff has.
  const renamed = files.find((f) => f.oldName === gitPath && f.name !== gitPath && ref && ref === f.originalRef);
  return renamed ? at(renamed, 'L') : null;
}

// One thread's comments, in order: what the daemon holds, which is Claude's answers, and the
// questions asked here, which the daemon keeps only as events. `after` is how many of the
// daemon's messages had been shown when a question was asked.
function threadMessages(messages, asked) {
  const stored = new Set(messages.filter((m) => m.role !== 'agent').map((m) => m.text));
  const mine = asked.filter((q) => !stored.has(q.text));
  const out = [];
  for (let i = 0; i <= messages.length; i++) {
    for (const q of mine) {
      if (Math.min(q.after, messages.length) === i) out.push({ role: 'user', text: q.text });
    }
    if (i < messages.length) out.push(messages[i]);
  }
  return out;
}

let vscode;
try { vscode = require('vscode'); } catch { /* loaded outside an extension host, e.g. under mocha */ }

const path = require('path');
const { WebCompanionClient } = require('./webcompanionClient');
const { loadConfig } = require('./webcompanionConfig');

let controller = null;
let current = null; // { repo, worktree, sid, files, ended }

const POLL_MS = 2000;
let pollTimer = null;
let polling = null; // the diff a poll is out for; one at a time, however slow the daemon
const openThreads = new Map(); // anchor -> { vsThread, version, messages }
const asked = new Map(); // sid + anchor -> [{ text, after }], kept while the same review is reopened

function askedOn(sid, anchor) {
  const key = `${sid}\n${anchor}`;
  if (!asked.has(key)) asked.set(key, []);
  return asked.get(key);
}

function commentingRangeProvider(document) {
  // No session, or one that has ended: nobody would get the question.
  if (!current || !current.sid || current.ended) return [];
  const decoded = decodeDocumentRef(document.uri);
  if (!decoded) return [];
  const anchor = anchorFor(current.files, decoded, 0, { worktree: current.worktree });
  if (anchor === null) return [];
  return [new vscode.Range(0, 0, document.lineCount - 1, 0)];
}

// pmdiff:// URIs carry {repo, ref, gitPath} base64-encoded in the query,
// exactly as diff.js's own decodeBlobUri does -- duplicated rather than
// imported, since diff.js does not export it and this module must not
// reach into diff.js's private encoding to stay independently testable.
function decodeDocumentRef(uri) {
  if (uri.scheme === 'pmdiff') {
    try {
      const { repo, ref, gitPath } = JSON.parse(Buffer.from(uri.query, 'base64').toString('utf8'));
      return { repo, ref, gitPath };
    } catch { return null; }
  }
  if (current && uri.scheme === 'file' && current.worktree) {
    const rel = path.relative(current.repo, uri.fsPath).split(path.sep).join('/');
    if (current.files.some((f) => f.name === rel)) return { repo: current.repo, ref: '', gitPath: rel, live: true };
  }
  return null;
}

function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
}

// VS Code keeps the ranges it was given per editor; setting the provider again asks anew.
function refreshRanges() {
  if (controller) controller.commentingRangeProvider = { provideCommentingRanges: commentingRangeProvider };
}

// The threads are taken off the editors, not only forgotten: the next poll draws the new
// diff's own, and one left behind would stand beside its twin.
function clearCurrentDiff() {
  stopPolling();
  current = null;
  for (const { vsThread } of openThreads.values()) vsThread.dispose();
  openThreads.clear();
  refreshRanges();
}

function setCurrentDiff(info) {
  clearCurrentDiff();
  current = info;
  if (!info.sid) return;
  refreshRanges();
  for (const [key, questions] of asked) {
    const [sid, anchor] = key.split('\n');
    if (sid === info.sid && questions.length) renderThread(anchor, { messages: [] }, null);
  }
  pollTimer = setInterval(pollOnce, POLL_MS);
}

// Polls the daemon for every anchor whose thread has moved since we last
// rendered it, and re-renders just those. `status.threads` maps anchor to a
// version marker the daemon bumps on every reply, so a poll that finds no
// version change costs one small GET and touches no CommentThread.
async function pollOnce() {
  const diff = current;
  if (!diff || !diff.sid || polling === diff) return;
  polling = diff;
  try {
    const cfg = await loadConfig();
    const client = new WebCompanionClient(`http://${cfg.bind}:${cfg.port}`);
    const status = await client.getPoll(diff.sid);
    for (const [anchor, version] of Object.entries(status.threads || {})) {
      if (current !== diff) return; // another diff was opened meanwhile: this answer is not its
      const known = openThreads.get(anchor);
      if (known && known.version === version) continue;
      const thread = await client.getThread(diff.sid, anchor);
      if (current !== diff) return;
      renderThread(anchor, thread, version);
    }
    // Only now: the last answer often comes just before the review is ended.
    if (current === diff && (status.finished || status.cancelled)) {
      diff.ended = true;
      stopPolling();
      refreshRanges();
    }
  } catch (err) {
    // A contract mismatch will never self-resolve by retrying -- the spec
    // requires it surface as a visible warning naming which side is old,
    // never a silent dead poll -- so stop here instead of hammering the
    // daemon every POLL_MS with a request that will keep failing the same
    // way. Any other error (a transient network hiccup, a 404 once the
    // session has already ended) is worth retrying and stays swallowed.
    if (err && err.contractMismatch && current === diff) {
      vscode.window.showWarningMessage(err.message);
      stopPolling();
    }
  } finally {
    if (polling === diff) polling = null;
  }
}

// Anchors are 1-based (<path>:<side>:<linenum>, matching real file line
// numbers); VS Code ranges are 0-based, hence the -1 here mirroring the +1
// in anchorFor above.
function renderThread(anchor, thread, version) {
  // Parsed from the right: the format is always <path>:<side>:<line>, and a
  // git path may itself legally contain a colon on Unix, which would shift
  // a plain split(':') on every field after it.
  const lastColon = anchor.lastIndexOf(':');
  const sideColon = anchor.lastIndexOf(':', lastColon - 1);
  const gitPath = anchor.slice(0, sideColon);
  const side = anchor.slice(sideColon + 1, lastColon);
  const lineStr = anchor.slice(lastColon + 1);
  const line = parseInt(lineStr, 10) - 1;
  const file = current.files.find((f) => f.name === gitPath);
  if (!file || !(line >= 0)) return;
  const oldPath = file.oldName || gitPath;
  // path matches diff.js's blobUri() convention exactly -- an absolute
  // path, not a repo-relative one -- so a thread this poll loop constructs
  // attaches to the same pmdiff:// URI identity an already-open editor
  // holds, rather than a different one VS Code treats as unrelated.
  const uri = side === 'L'
    ? vscode.Uri.from({ scheme: 'pmdiff', path: path.join(current.repo, oldPath),
        query: Buffer.from(JSON.stringify({ repo: current.repo, ref: file.originalRef, gitPath: oldPath })).toString('base64') })
    : (current.worktree
        ? vscode.Uri.file(path.join(current.repo, gitPath))
        : vscode.Uri.from({ scheme: 'pmdiff', path: path.join(current.repo, gitPath),
            query: Buffer.from(JSON.stringify({ repo: current.repo, ref: file.modifiedRef, gitPath })).toString('base64') }));
  const range = new vscode.Range(line, 0, line, 0);
  const messages = thread.messages || [];
  let entry = openThreads.get(anchor);
  if (!entry) {
    entry = { vsThread: controller.createCommentThread(uri, range, []), version, messages };
    openThreads.set(anchor, entry);
  }
  entry.messages = messages;
  entry.version = version;
  showComments(anchor, entry);
  entry.vsThread.contextValue = undefined; // reply has landed; no longer waiting on Claude
}

function showComments(anchor, entry) {
  entry.vsThread.comments = threadMessages(entry.messages, askedOn(current.sid, anchor)).map((m) => ({
    body: m.text,
    mode: vscode.CommentMode.Preview,
    author: { name: m.role === 'agent' ? 'Claude' : 'You' },
  }));
}

function register(context) {
  if (!vscode) return;
  controller = vscode.comments.createCommentController('petrosMakrisReview', 'Diff review');
  refreshRanges();
  context.subscriptions.push({ dispose: clearCurrentDiff });
  context.subscriptions.push(controller);

  context.subscriptions.push(
    vscode.commands.registerCommand('petrosMakris.submitReviewComment', async (reply) => {
      const diff = current;
      const decoded = decodeDocumentRef(reply.thread.uri);
      const line = reply.thread.range.start.line;
      const anchor = diff && decoded
        && anchorFor(diff.files, decoded, line, { worktree: diff.worktree });
      try {
        if (!anchor) throw new Error('this line is not in the diff that is open now.');
        if (!diff.sid) throw new Error('this diff was opened without a session to ask. Open it again with show-diff.');
        if (diff.ended) throw new Error('this review has ended. Open the diff again to ask more.');
        const cfg = await loadConfig();
        const client = new WebCompanionClient(`http://${cfg.bind}:${cfg.port}`);
        await client.submit(diff.sid, anchor, reply.text);
      } catch (err) {
        // Without the message, a rejected submit (daemon down, contract mismatch, a
        // real server-side bug) is only in the extension host log. Thrown on, because VS Code
        // empties the comment box once this command returns: failing keeps the typed text.
        vscode.window.showErrorMessage(`Could not send the comment to Claude: ${err.message}`);
        throw err;
      }
      const known = current === diff ? openThreads.get(anchor) : undefined;
      askedOn(diff.sid, anchor).push({ text: reply.text, after: known ? known.messages.length : 0 });
      // Another diff was opened while this was on its way: it draws its own threads.
      if (current !== diff) { reply.thread.dispose(); return; }
      // VS Code created this thread itself (the user typed into the "+" gutter
      // widget), so the poll loop has never seen it. Track it under its anchor
      // now, with no known version, so the next pollOnce() that finds this
      // anchor's version changed updates THIS thread instead of standing up a
      // second, duplicate one at the same spot. A second "+" on a line that has
      // a thread joins that one, where the answer will be shown.
      const entry = known || { vsThread: reply.thread, version: null, messages: [] };
      openThreads.set(anchor, entry);
      if (entry.vsThread !== reply.thread) reply.thread.dispose();
      showComments(anchor, entry);
      entry.vsThread.contextValue = 'pending';
    }),
  );
}

module.exports = { anchorFor, threadMessages, setCurrentDiff, clearCurrentDiff, pollOnce, register };
