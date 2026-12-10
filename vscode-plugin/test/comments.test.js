const assert = require('assert');
const http = require('http');
const { loadExtension, Uri } = require('./fakeVscode');

const REPO = '/work/a b';
const blob = (ref, gitPath) => Uri.from({
  scheme: 'pmdiff', path: `${REPO}/${gitPath}`,
  query: Buffer.from(JSON.stringify({ repo: REPO, ref, gitPath })).toString('base64'),
});

describe('comments on an open diff', () => {
  let ext, server, daemon;
  const FILES = [
    { name: 'src/a.py', oldName: 'src/a.py', originalRef: 'base', modifiedRef: 'head' },
    { name: 'src/new.py', oldName: 'src/old.py', originalRef: 'base', modifiedRef: 'head' },
  ];
  const diff = (more = {}) => ({ repo: REPO, worktree: false, sid: 's1', files: FILES, ...more });
  const ask = (text, uri = blob('head', 'src/a.py'), line = 4) => {
    const thread = { uri, range: { start: { line } }, comments: [], disposed: false, dispose() { this.disposed = true; } };
    const done = ext.seen.commands['petrosMakris.submitReviewComment']({ thread, text });
    return { thread, done };
  };
  const ranges = (uri) => ext.seen.controller.commentingRangeProvider.provideCommentingRanges({ uri, lineCount: 9 });
  const bodies = (thread) => thread.comments.map((c) => `${c.author.name}: ${c.body}`);

  beforeEach(async () => {
    daemon = { threads: {}, poll: {}, submitted: [], hold: null };
    server = http.createServer((req, res) => {
      const json = (status, body) => { res.writeHead(status); res.end(JSON.stringify(body)); };
      let body = '';
      req.on('data', (c) => (body += c));
      req.on('end', async () => {
        const url = decodeURIComponent(req.url.split('?')[0]);
        if (daemon.hold) await daemon.hold(url);
        if (url.endsWith('/poll')) {
          return json(200, { threads: Object.fromEntries(Object.entries(daemon.threads).map(([k, v]) => [k, v.length])), ...daemon.poll });
        }
        if (url.endsWith('/api/submit')) { daemon.submitted.push(JSON.parse(body)); return json(202, { event_id: 'e' }); }
        const anchor = url.split('/threads/')[1];
        if (daemon.broken === anchor) return json(404, 'no such session');
        return json(200, { anchor, messages: daemon.threads[anchor].map((text) => ({ role: 'agent', text })) });
      });
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    ext = loadExtension();
    ext.useDaemon(server.address().port);
    ext.reviewComments.register(ext.context);
  });
  afterEach(() => { ext.unload(); server.close(); server.closeAllConnections(); });

  it('a question whose sending fails keeps its text: the command fails and says why', async () => {
    ext.reviewComments.setCurrentDiff(diff());
    ext.useDaemon(1);
    await assert.rejects(ask('why?').done);
    assert.match(ext.seen.errors[0], /Could not send/);
  });

  it('a missing daemon config is said, not swallowed', async () => {
    ext.reviewComments.setCurrentDiff(diff());
    require('fs').rmSync(`${ext.home}/.claude`, { recursive: true });
    await assert.rejects(ask('why?').done);
    assert.match(ext.seen.errors[0], /Could not send/);
  });

  it('a question on a line of a diff no longer open is refused out loud', async () => {
    ext.reviewComments.setCurrentDiff(diff());
    await assert.rejects(ask('why?', blob('older-head', 'src/a.py')).done);
    assert.match(ext.seen.errors[0], /not in the diff/);
    assert.deepStrictEqual(ranges(blob('older-head', 'src/a.py')), []);
  });

  it('a diff opened without a session offers no comments', async () => {
    ext.reviewComments.setCurrentDiff(diff({ sid: '' }));
    assert.deepStrictEqual(ranges(blob('head', 'src/a.py')), []);
    await assert.rejects(ask('why?').done);
    assert.match(ext.seen.errors[0], /without a session/);
    ext.reviewComments.setCurrentDiff(diff());
    assert.strictEqual(ranges(blob('head', 'src/a.py')).length, 1);
  });

  it("the question stays above Claude's answer, and a follow-up below it", async () => {
    ext.reviewComments.setCurrentDiff(diff());
    const { thread, done } = ask('why?');
    await done;
    daemon.threads['src/a.py:R:5'] = ['because'];
    await ext.reviewComments.pollOnce();
    assert.deepStrictEqual(bodies(thread), ['You: why?', 'Claude: because']);
    await ext.seen.commands['petrosMakris.submitReviewComment']({ thread, text: 'and Ω?' });
    assert.deepStrictEqual(bodies(thread), ['You: why?', 'Claude: because', 'You: and Ω?']);
    daemon.threads['src/a.py:R:5'].push('so');
    await ext.reviewComments.pollOnce();
    assert.deepStrictEqual(bodies(thread), ['You: why?', 'Claude: because', 'You: and Ω?', 'Claude: so']);
    assert.strictEqual(ext.seen.threads.length, 0, 'no second thread on the line');
  });

  it('a second thread started on a line joins the first, where the answer comes', async () => {
    ext.reviewComments.setCurrentDiff(diff());
    const first = ask('one'); await first.done;
    const second = ask('two'); await second.done;
    assert.ok(second.thread.disposed);
    assert.deepStrictEqual(bodies(first.thread), ['You: one', 'You: two']);
  });

  it('opening the diff again leaves one thread on a line, with its question', async () => {
    ext.reviewComments.setCurrentDiff(diff());
    const first = ask('why?'); await first.done;
    daemon.threads['src/a.py:R:5'] = ['because'];
    await ext.reviewComments.pollOnce();
    ext.reviewComments.setCurrentDiff(diff({ sid: '' }));   // show-diff opens it once without its session first
    ext.reviewComments.setCurrentDiff(diff());
    await ext.reviewComments.pollOnce();
    const live = [first.thread, ...ext.seen.threads].filter((t) => !t.disposed);
    assert.strictEqual(live.length, 1);
    assert.deepStrictEqual(bodies(live[0]), ['You: why?', 'Claude: because']);
  });

  it('clearing the diff takes its threads away and stops asking the daemon', async () => {
    daemon.threads['src/a.py:R:5'] = ['because'];
    ext.reviewComments.setCurrentDiff(diff());
    await ext.reviewComments.pollOnce();
    assert.strictEqual(ext.seen.threads.length, 1);
    ext.diff.register(ext.context);
    await ext.seen.commands['petrosMakris.clearDiff']();
    assert.ok(ext.seen.threads[0].disposed);
    let polls = 0;
    daemon.hold = async () => { polls += 1; };
    await ext.reviewComments.pollOnce();
    assert.strictEqual(polls, 0);
  });

  it('switching the extension off stops its poll timer', () => {
    const realClear = global.clearInterval;
    const cleared = [];
    global.clearInterval = (t) => { cleared.push(t); realClear(t); };
    try {
      ext.reviewComments.setCurrentDiff(diff());
      for (const s of ext.context.subscriptions) s.dispose();
    } finally { global.clearInterval = realClear; }
    assert.strictEqual(cleared.length, 1);
  });

  it("the answer that came just before the review ended is still shown, then comments stop", async () => {
    ext.reviewComments.setCurrentDiff(diff());
    const { thread, done } = ask('why?'); await done;
    daemon.threads['src/a.py:R:5'] = ['because'];
    daemon.poll = { finished: true };
    await ext.reviewComments.pollOnce();
    assert.deepStrictEqual(bodies(thread), ['You: why?', 'Claude: because']);
    assert.deepStrictEqual(ranges(blob('head', 'src/a.py')), []);
    await assert.rejects(ask('one more?').done);
    assert.match(ext.seen.errors[0], /ended/);
    assert.strictEqual(daemon.submitted.length, 1);
  });

  it("a slow answer about an earlier diff is not drawn on the one opened since, nor does its end end it", async () => {
    daemon.threads['src/a.py:R:5'] = ['old'];
    daemon.poll = { finished: true };
    let release;
    daemon.hold = (url) => (url.includes('/s/s1/threads/') ? new Promise((r) => { release = r; }) : null);
    ext.reviewComments.setCurrentDiff(diff());
    const late = ext.reviewComments.pollOnce();
    while (!release) await new Promise((r) => setTimeout(r, 5));
    ext.reviewComments.setCurrentDiff(diff({ sid: 's2' }));
    release();
    await late;
    assert.strictEqual(ext.seen.threads.length, 0);
    assert.strictEqual(ranges(blob('head', 'src/a.py')).length, 1);
  });

  it('polls do not pile up on a slow daemon', async () => {
    let polls = 0, release;
    daemon.hold = () => { polls += 1; return new Promise((r) => { release = r; }); };
    ext.reviewComments.setCurrentDiff(diff());
    const first = ext.reviewComments.pollOnce();
    while (!release) await new Promise((r) => setTimeout(r, 5));
    await ext.reviewComments.pollOnce();
    release();
    await first;
    assert.strictEqual(polls, 1);
  });

  it('a failing request for a file with "contract" in its name is not a contract mismatch', async () => {
    daemon.threads['src/contract.py:R:1'] = ['x'];
    daemon.broken = 'src/contract.py:R:1';
    ext.reviewComments.setCurrentDiff(diff());
    await ext.reviewComments.pollOnce();
    assert.deepStrictEqual(ext.seen.warnings, []);
  });

  it('a new file in the working tree is commented on its right side', async () => {
    ext.reviewComments.setCurrentDiff(diff({
      worktree: true, files: [{ name: 'src/fresh.py', oldName: 'src/fresh.py', originalRef: '', modifiedRef: '' }],
    }));
    await ask('why?', Uri.file(`${REPO}/src/fresh.py`)).done;
    await ask('empty?', blob('', 'src/fresh.py'), 0).done;
    assert.deepStrictEqual(daemon.submitted.map((s) => s.anchor), ['src/fresh.py:R:5', 'src/fresh.py:L:1']);
  });

  it("a renamed file's left side can be asked about, and its answer lands there", async () => {
    ext.reviewComments.setCurrentDiff(diff());
    const left = blob('base', 'src/old.py');
    assert.strictEqual(ranges(left).length, 1);
    await ask('why?', left).done;
    assert.strictEqual(daemon.submitted[0].anchor, 'src/new.py:L:5');
    ext.reviewComments.setCurrentDiff(diff());
    const [thread] = ext.seen.threads;
    assert.deepStrictEqual([thread.uri.path, thread.uri.query], [left.path, left.query]);
  });
});
