const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const { loadExtension } = require('./fakeVscode');

describe('opening a diff', () => {
  let ext, tmp, repo;
  const realPath = process.env.PATH;
  const git = (...args) => execFileSync('git', ['-C', repo, '-c', 'user.name=alex', '-c', 'user.email=alex@example.org', ...args],
    { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], env: { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null' } }).trim();
  const write = (name, text) => {
    fs.mkdirSync(path.dirname(path.join(repo, name)), { recursive: true });
    fs.writeFileSync(path.join(repo, name), text);
  };
  // What a window receives: the query show-diff.sh writes, percent-decoded once by VS Code.
  const open = (fields) => ext.seen.uriHandler.handleUri({
    path: '/diff',
    query: Object.entries({ repo, base: 'HEAD', head: 'worktree', ...fields }).map(([k, v]) => `${k}=${v}`).join('&'),
  });
  const opened = () => ext.seen.executed.filter(([name]) => name === 'vscode.changes');
  const shown = () => opened().map(([, , files]) => files.map(([uri]) => uri.path));
  const settled = async () => { for (let i = 0; i < 400 && !opened().length && !ext.seen.errors.length && !ext.seen.warnings.length; i++) await new Promise((r) => setTimeout(r, 10)); };

  beforeEach(() => {
    tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'diff test ')));
    repo = path.join(tmp, 'a b');
    fs.mkdirSync(repo);
    git('init', '-q');
    write('one.txt', '1\n');
    write('sub/two.txt', '2\n');
    git('add', '.');
    git('commit', '-qm', 'first');
    write('one.txt', '1a\n');
    write('sub/two.txt', '2a\n');
    ext = loadExtension();
    ext.diff.register(ext.context);
  });
  afterEach(() => {
    process.env.PATH = realPath;
    ext.unload();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it('a checkout folder with a space in its name opens', async () => {
    await open({});
    await settled();
    assert.deepStrictEqual(shown(), [[`${repo}/one.txt`, `${repo}/sub/two.txt`]]);
  });

  it('a folder and a title with + and & in them arrive whole', async () => {
    fs.renameSync(repo, path.join(tmp, 'c++ & d%41'));
    repo = path.join(tmp, 'c++ & d%41');
    fs.renameSync(repo, repo.replace('c++ & d', 'c++&d'));
    repo = repo.replace('c++ & d', 'c++&d');
    await open({ title: 'R&D of C++' });
    await settled();
    assert.deepStrictEqual(ext.seen.errors, []);
    assert.strictEqual(opened()[0][1], 'R&D of C++');
    assert.strictEqual(shown()[0][0], `${repo}/one.txt`);
  });

  it('a subfolder of a checkout shows the files where they are', async () => {
    const top = repo;
    write('sub/fresh.txt', 'new\n');
    await open({ repo: path.join(repo, 'sub') });
    await settled();
    for (const p of shown()[0]) assert.ok(fs.existsSync(p), p);
    assert.ok(shown()[0].includes(`${top}/sub/two.txt`) && shown()[0].includes(`${top}/sub/fresh.txt`), shown()[0]);
    // show-diff.sh finds its verdict in the log by the name it passed.
    const log = fs.readFileSync(path.join(ext.home, '.pmdiff.log'), 'utf8').trim().split('\n').map(JSON.parse);
    assert.strictEqual(log.find((r) => r.event === 'diff').repo, path.join(top, 'sub'));
  });

  it('a nested checkout, which git lists as a folder, is not shown as a file', async () => {
    const nested = path.join(repo, 'nested');
    fs.mkdirSync(nested);
    const outer = repo;
    repo = nested;
    git('init', '-q'); write('x.txt', 'x'); git('add', '.'); git('commit', '-qm', 'n');
    repo = outer;
    await open({});
    await settled();
    assert.deepStrictEqual(shown(), [[`${repo}/one.txt`, `${repo}/sub/two.txt`]]);
  });

  it('a window holding the checkout under its other name, a symlink, opens it', async () => {
    const link = path.join(tmp, 'link');
    fs.symlinkSync(repo, link);
    ext.vscode.workspace.workspaceFolders = [{ uri: ext.vscode.Uri.file(link) }];
    await open({});
    await settled();
    assert.deepStrictEqual(ext.seen.warnings, []);
    assert.strictEqual(opened().length, 1);
  });

  it('a window holding another project refuses', async () => {
    ext.vscode.workspace.workspaceFolders = [{ uri: ext.vscode.Uri.file(os.homedir()) }];
    await open({});
    await settled();
    assert.strictEqual(opened().length, 0);
    assert.match(ext.seen.warnings[0], /not opened here/);
  });

  it('a slow first request does not land over the second', async () => {
    const bin = path.join(tmp, 'bin');
    fs.mkdirSync(bin);
    const real = execFileSync('sh', ['-c', 'command -v git'], { encoding: 'utf8' }).trim();
    // Only the first request's base is asked for as HEAD, and only that one is slow.
    fs.writeFileSync(path.join(bin, 'git'), `#!/bin/sh\ncase "$*" in *"HEAD^{commit}"*) sleep 0.4 ;; esac\nexec "${real}" "$@"\n`, { mode: 0o755 });
    const sha = git('rev-parse', 'HEAD');
    process.env.PATH = `${bin}:${realPath}`;
    open({ title: 'first' });
    open({ base: sha, title: 'second', sid: 's' });
    for (let i = 0; i < 300 && opened().length < 2; i++) await new Promise((r) => setTimeout(r, 10));
    assert.deepStrictEqual(opened().map(([, label]) => label), ['first', 'second']);
  });

  it('a git that was killed is an error, never an empty side', async () => {
    await open({});
    await settled();
    const original = opened()[0][2][0][1];
    assert.strictEqual(Buffer.from(await ext.seen.fs.pmdiff.readFile(original)).toString(), '1\n');
    const bin = path.join(tmp, 'bin');
    fs.mkdirSync(bin);
    fs.writeFileSync(path.join(bin, 'git'), '#!/bin/sh\nkill -9 $$\n', { mode: 0o755 });
    process.env.PATH = bin;
    await assert.rejects(ext.seen.fs.pmdiff.readFile(original), /Unavailable/);
  });

  it('a restored tab of one file wakes the extension that serves it', () => {
    const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'package.json'), 'utf8'));
    assert.ok(manifest.activationEvents.includes(`onFileSystem:${ext.diff.SCHEME}`));
  });
});

describe('the markdown preview width', () => {
  it('applies to the default theme too, before anybody picks one', async () => {
    const ext = loadExtension();
    try {
      const dir = path.join(ext.home, 'dist', 'markdown-themes');
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, 'dracula-mono.css'), 'body {}');
      ext.extension.activate(ext.context);
      await new Promise((r) => setTimeout(r, 50)); // its own first write
      ext.seen.maxWidth = 777;
      for (const fn of ext.seen.config) await fn({ affectsConfiguration: () => true });
      assert.match(fs.readFileSync(path.join(dir, 'active.css'), 'utf8'), /777px/);
      for (const s of ext.context.subscriptions) s.dispose();
    } finally { ext.unload(); }
  });
});
