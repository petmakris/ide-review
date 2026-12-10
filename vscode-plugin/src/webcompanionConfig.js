// Reads webcompanion's own config file -- the fixed, documented path every
// consumer (the CLI, and now this extension) reads, per the daemon's
// "one file, no discovery poll" design.

const fs = require('fs/promises');
const os = require('os');
const path = require('path');

const DEFAULT_PATH = path.join(os.homedir(), '.claude', 'webcompanion', 'config.json');

// The daemon's own defaults, for a config file that leaves them out.
const DEFAULT_BIND = '127.0.0.1';
const DEFAULT_PORT = 3080;

async function loadConfig(configPath = DEFAULT_PATH) {
  const raw = await fs.readFile(configPath, 'utf8');
  const cfg = JSON.parse(raw);
  // `bind` is where the daemon listens, which may be every address; a client calls loopback.
  const everywhere = ['', '0.0.0.0', '::', '[::]'].includes(cfg.bind || '');
  const host = everywhere ? DEFAULT_BIND : cfg.bind;
  return {
    ...cfg,
    bind: host.includes(':') && !host.startsWith('[') ? `[${host}]` : host,
    port: cfg.port || DEFAULT_PORT,
  };
}

module.exports = { loadConfig, DEFAULT_PATH };
