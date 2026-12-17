/* Starts the real FastAPI app with synthetic connectors for the browser QA scripts.
 *
 * Runs tests/e2e_app_server.py: the real app, real headers, real access gate and the
 * test fake connectors, with a fresh temporary state directory and per-run secrets.
 * The invite code is synthetic and generated per call. No live source is contacted.
 * Shared by scripts/evidence_atlas_e2e.cjs and scripts/evidence_atlas_a11y.cjs.
 */
'use strict';
const crypto = require('node:crypto');
const path = require('node:path');
const { spawn } = require('node:child_process');

const ROOT = path.join(__dirname, '..');

/** @returns {Promise<{url: string, token: string, stop(): Promise<void>}>} */
function startServer() {
  const python = process.env.PYTHON || 'python';
  const token = 'e2e-synthetic-invite-' + crypto.randomBytes(18).toString('hex');
  const child = spawn(python, [path.join(ROOT, 'tests/e2e_app_server.py')], {
    cwd: ROOT, env: { ...process.env, MEDICAL_AI_E2E_TOKEN: token }, stdio: ['ignore', 'pipe', 'pipe'],
  });
  let stderr = '';
  child.stderr.on('data', chunk => { stderr += chunk; });
  const stop = () => new Promise(resolve => {
    if (child.exitCode !== null || child.signalCode !== null) { resolve(); return; }
    child.once('exit', () => resolve());
    child.kill('SIGTERM');
  });
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { child.kill('SIGTERM'); reject(new Error('e2e server did not start:\n' + stderr)); }, 30000);
    child.stdout.on('data', chunk => {
      const match = String(chunk).match(/READY (\d+)/);
      if (match) { clearTimeout(timer); resolve({ url: `http://127.0.0.1:${match[1]}`, token, stop }); }
    });
    child.on('exit', code => { clearTimeout(timer); reject(new Error(`e2e server exited ${code}:\n${stderr}`)); });
  });
}

module.exports = { startServer };
