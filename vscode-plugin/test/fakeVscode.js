// A stand-in for the `vscode` module, which exists only inside a running editor: enough of it to load the extension's
// own modules under mocha and watch what they ask of the editor. Not a test file itself.
const Module = require('module');
const fs = require('fs');
const os = require('os');
const path = require('path');

const SRC = path.join(__dirname, '..', 'src');

class Uri {
  constructor(parts) { Object.assign(this, { scheme: '', path: '', query: '', ...parts }); }
  get fsPath() { return this.path; }
  static from(parts) { return new Uri(parts); }
  static file(p) { return new Uri({ scheme: 'file', path: p }); }
}

class TabInputTextMultiDiff {}

function fakeVscode() {
  const seen = { errors: [], warnings: [], infos: [], executed: [], threads: [], commands: {}, fs: {}, config: [] };
  const on = { command: async () => {} };
  const disposable = () => ({ dispose() {} });
  const vscode = {
    Uri,
    TabInputTextMultiDiff,
    Range: class { constructor(a, b, c, d) { this.start = { line: a, character: b }; this.end = { line: c, character: d }; } },
    EventEmitter: class { constructor() { this.event = disposable; } fire() {} },
    Disposable: class { dispose() {} },
    TreeItem: class { constructor(label) { this.label = label; } },
    TreeItemCollapsibleState: { Expanded: 2 },
    CommentMode: { Preview: 1 },
    ConfigurationTarget: { Global: 1 },
    FileType: { File: 1 },
    FilePermission: { Readonly: 1 },
    FileSystemError: {
      NoPermissions: (m) => new Error(`NoPermissions ${m}`),
      Unavailable: (m) => new Error(`Unavailable ${m}`),
    },
    workspace: {
      workspaceFolders: [],
      registerFileSystemProvider: (scheme, provider) => { seen.fs[scheme] = provider; return disposable(); },
      getConfiguration: () => ({ get: (_, fallback) => (seen.maxWidth === undefined ? fallback : seen.maxWidth), update: async () => {} }),
      onDidChangeConfiguration: (fn) => { seen.config.push(fn); return disposable(); },
    },
    window: {
      tabGroups: { all: [], close: async () => {} },
      createTreeView: () => ({ dispose() {} }),
      registerUriHandler: (h) => { seen.uriHandler = h; return disposable(); },
      showErrorMessage: (m) => seen.errors.push(m),
      showWarningMessage: (m) => seen.warnings.push(m),
      showInformationMessage: (m) => seen.infos.push(m),
    },
    commands: {
      registerCommand: (name, fn) => { seen.commands[name] = fn; return disposable(); },
      executeCommand: async (name, ...args) => { seen.executed.push([name, ...args]); return on.command(name, ...args); },
    },
    comments: {
      createCommentController: () => {
        seen.controller = {
          dispose() {},
          createCommentThread(uri, range, comments) {
            const thread = { uri, range, comments, disposed: false, dispose() { this.disposed = true; } };
            seen.threads.push(thread);
            return thread;
          },
        };
        return seen.controller;
      },
    },
  };
  return { vscode, seen, on };
}

// The extension's modules, loaded fresh against a fake editor and an empty home.
function loadExtension() {
  const fake = fakeVscode();
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'ext-home-'));
  const realHome = process.env.HOME;
  const realLoad = Module._load;
  const loaded = {};
  // diff.js requires ./reviewComments late, at call time, so the set stays in the cache until unload().
  for (const key of Object.keys(require.cache)) if (key.startsWith(SRC + path.sep)) delete require.cache[key];
  process.env.HOME = home;
  Module._load = function load(request, ...rest) {
    return request === 'vscode' ? fake.vscode : realLoad.call(this, request, ...rest);
  };
  try {
    for (const name of ['webcompanionConfig', 'reviewComments', 'diff', 'extension']) loaded[name] = require(path.join(SRC, name));
  } finally {
    Module._load = realLoad;
    process.env.HOME = realHome;
  }
  const context = {
    subscriptions: [],
    globalState: { values: {}, get(k) { return this.values[k]; }, update(k, v) { this.values[k] = v; } },
    extensionUri: Uri.file(home),
  };
  return {
    ...fake, ...loaded, home, context,
    useDaemon(port) {
      const dir = path.join(home, '.claude', 'webcompanion');
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, 'config.json'), JSON.stringify({ bind: '127.0.0.1', port }));
    },
    unload() {
      loaded.reviewComments.clearCurrentDiff();
      for (const key of Object.keys(require.cache)) if (key.startsWith(SRC + path.sep)) delete require.cache[key];
      fs.rmSync(home, { recursive: true, force: true });
    },
  };
}

module.exports = { loadExtension, Uri };
