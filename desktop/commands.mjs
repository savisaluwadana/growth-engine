// Runs the same commands you would type in the terminal: docker compose and ge.py.
import { execFile, spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

// An app opened from the Finder does not know these folders by itself.
const PATH = [process.env.PATH, '/opt/homebrew/bin', '/usr/local/bin', join(homedir(), '.docker/bin'), '/Applications/Docker.app/Contents/Resources/bin',
  ...['3.14', '3.13', '3.12'].map((v) => `/Library/Frameworks/Python.framework/Versions/${v}/bin`)].filter(Boolean).join(':');
export const env = { ...process.env, PATH, PYTHONUNBUFFERED: '1' };

export const isRepo = (folder) => Boolean(folder) && ['ge.py', 'compose.yaml', 'growth/hub.py'].every((f) => existsSync(join(folder, f)));

export function readEnv(file) {
  const values = {};
  if (!existsSync(file)) return values;
  for (const line of readFileSync(file, 'utf8').split('\n')) {
    const found = /^([A-Z0-9_]+)=(.*)$/.exec(line.trim());
    if (found) values[found[1]] = found[2].trim().replace(/^['"]|['"]$/g, '');
  }
  return values;
}

const quick = (command, args, cwd) => new Promise((done) => execFile(command, args, { env, cwd, timeout: 20000 }, (error, out) => done(error ? null : out.trim())));

export async function findPython() {
  for (const name of ['python3.14', 'python3.13', 'python3.12', 'python3']) {
    if (await quick(name, ['-c', 'import sys; sys.exit(sys.version_info < (3, 12))']) !== null) return name;
  }
  return null;
}

export const dockerRuns = async () => (await quick('docker', ['info', '--format', '{{.ServerVersion}}'])) !== null;
export const dockerExists = async () => (await quick('docker', ['--version'])) !== null;

/** Runs one command and passes on every line it prints. */
export function run(command, args, cwd, say) {
  return new Promise((done, fail) => {
    say(`$ ${[command, ...args].join(' ')}`);
    const child = spawn(command, args, { cwd, env, stdio: ['ignore', 'pipe', 'pipe'] });
    let last = '';
    for (const stream of [child.stdout, child.stderr]) {
      stream.setEncoding('utf8');
      stream.on('data', (text) => { for (const line of text.split(/[\r\n]+/)) if (line.trim()) { last = line.trim(); say(line); } });
    }
    child.on('error', () => fail(new Error(`${command} was not found.`)));
    child.on('close', (code) => (code ? fail(new Error(last || `${command} stopped with an error.`)) : done()));
  });
}

/** Starts something that stays on. */
export const keep = (command, args, cwd) => spawn(command, args, { cwd, env, stdio: 'ignore' }).on('error', () => {});

export const wait = (ms) => new Promise((done) => setTimeout(done, ms));
export async function answers(address, limit = 3000) {
  try { await fetch(address, { signal: AbortSignal.timeout(limit), redirect: 'manual' }); return true; } catch { return false; }
}
