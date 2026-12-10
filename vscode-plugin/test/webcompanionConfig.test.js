const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { loadConfig } = require('../src/webcompanionConfig');

describe('loadConfig', () => {
  it('reads bind and port from the config file', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wc-'));
    const file = path.join(dir, 'config.json');
    fs.writeFileSync(file, JSON.stringify({ bind: '127.0.0.1', port: 4242, token: 'x' }));
    const cfg = await loadConfig(file);
    assert.strictEqual(cfg.port, 4242);
    assert.strictEqual(cfg.bind, '127.0.0.1');
  });

  it('calls loopback for a daemon listening everywhere, and the default port when none is named', async () => {
    const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'wc-')), 'config.json');
    for (const [written, url] of [
      [{ bind: '0.0.0.0', port: 4242 }, 'http://127.0.0.1:4242'],
      [{ bind: '::', port: 4242 }, 'http://127.0.0.1:4242'],
      [{ bind: '::1', port: 4242 }, 'http://[::1]:4242'],
      [{ token: 'x' }, 'http://127.0.0.1:3080'],
    ]) {
      fs.writeFileSync(file, JSON.stringify(written));
      const cfg = await loadConfig(file);
      assert.strictEqual(new URL(`http://${cfg.bind}:${cfg.port}`).origin, url);
    }
  });

  it('rejects when the config file does not exist', async () => {
    await assert.rejects(loadConfig('/nonexistent/config.json'));
  });
});
