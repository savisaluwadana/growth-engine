// Growth Engine for the Mac: one window for your workspaces, Nod, Postiz, Sellbird, n8n and Baserow.
import { app, BrowserWindow, dialog, ipcMain, Menu, nativeTheme, session, shell, WebContentsView } from 'electron';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { answers, dockerExists, dockerRuns, env, findPython, isRepo, keep, readEnv, run, wait } from './commands.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const SETUP = pathToFileURL(join(here, 'setup.html')).href;
const RAIL = 248;
let window, open = '', busy = false;
const views = new Map();

// ---- Where the repo is ----

const memory = () => join(app.getPath('userData'), 'settings.json');
function remembered() { try { return JSON.parse(readFileSync(memory(), 'utf8')).repo; } catch { return ''; } }
function remember(folder) {
  mkdirSync(app.getPath('userData'), { recursive: true });
  writeFileSync(memory(), JSON.stringify({ repo: folder }));
}
function repo() {
  const guesses = [process.env.GROWTH_ENGINE_REPO, remembered(), resolve(here, '..'), resolve(app.getAppPath(), '../../../../../..')];
  return guesses.find(isRepo) || '';
}
const envFile = () => join(repo(), '.env');
const settings = () => (repo() ? readEnv(envFile()) : {});
const port = (name, usual) => settings()[name] || usual;
const hub = () => `http://localhost:${port('HUB_PORT', '8090')}`;
const nodFile = () => join(repo(), '.tools/nod/deployment/self-host/.env');
const nod = () => `http://localhost:${readEnv(nodFile()).PORT || '4310'}`;

// ---- Safety: every page stays on its own address, and gets no access to the computer ----

/** The same address. Twenty gives each workspace its own name in front of localhost, on the same port. */
function same(url, home) {
  const [a, b] = [new URL(url), new URL(home)];
  return a.origin === b.origin || (b.port === port('TWENTY_PORT', '3020') && a.protocol === 'http:' && a.port === b.port && /^[a-z0-9-]+\.localhost$/.test(a.hostname));
}

function guard(contents, home) {
  const outside = (url) => { if (/^(https?|mailto):/.test(url)) shell.openExternal(url); };
  contents.setWindowOpenHandler(({ url }) => { outside(url); return { action: 'deny' }; });
  contents.on('will-navigate', (event, url) => {
    if (!same(url, home())) { event.preventDefault(); outside(url); }
  });
  contents.session.setPermissionRequestHandler((_, permission, answer) => answer(['clipboard-sanitized-write', 'fullscreen'].includes(permission)));
}
const safe = { contextIsolation: true, sandbox: true, nodeIntegration: false };

/** Only our own screens may use these. A tool such as Postiz never can. */
function from(event, page) {
  const url = event.senderFrame?.url || '';
  if (event.sender !== window?.webContents || event.senderFrame !== event.sender.mainFrame) return false;
  return page === 'setup' ? url === SETUP : new URL(url).origin === hub();
}
const handle = (name, page, action) => ipcMain.handle(name, (event, ...given) => {
  if (!from(event, page)) throw new Error('Not allowed.');
  return action(...given);
});

// ---- The other tools, inside the same window ----

function place() {
  const { width, height } = window.getContentBounds();
  if (open) views.get(open)?.setBounds({ x: RAIL, y: 0, width: Math.max(0, width - RAIL), height });
}
function closeTool() {
  latest += 1;
  if (open && views.has(open)) window.contentView.removeChildView(views.get(open));
  open = '';
}

function salesPort(slug) {
  try { return JSON.parse(readFileSync(join(repo(), '.ge/ports.json'), 'utf8'))[slug]; } catch { return 0; }
}
function address(tool, slug) {
  if (tool === 'chat') return nod();
  if (tool === 'sales') return salesPort(slug) ? `http://127.0.0.1:${salesPort(slug)}` : '';
  const known = { posts: ['POSTIZ_PORT', '4007'], steps: ['N8N_PORT', '5678'], slides: ['CAROUSEL_PORT', '3055'], data: ['BASEROW_PORT', '8085'], crm: ['TWENTY_PORT', '3020'] }[tool];
  return known ? `http://localhost:${port(...known)}` : '';
}

/** Signs in to Nod and Sellbird with the keys that are already on this computer. */
async function prepare(tool, slug, url, store) {
  if (tool === 'chat') {
    const key = readEnv(nodFile()).NOD_AUTH_TOKEN;
    if (key) await store.cookies.set({ url, name: `nod-access-${new URL(url).port}`, value: key, path: '/', httpOnly: true, sameSite: 'strict', expirationDate: Date.now() / 1000 + 86400 * 90 });
  }
  if (tool === 'sales') {
    const file = join(repo(), 'outreach', slug, 'data/dashboard-token');
    if (existsSync(file)) return `${url}/#token=${readFileSync(file, 'utf8').trim()}`;
  }
  return url;
}

/** Sellbird runs next to Docker, so the app starts this workspace's copy when you open it. */
const sellers = new Map();
async function startSales(slug, url) {
  if (await answers(url) || !existsSync(join(repo(), 'outreach', slug))) return;
  if (!sellers.has(slug)) {
    const python = await findPython();
    if (!python) return;
    const child = keep(python, ['ge.py', 'sellbird', slug, 'dashboard'], repo());
    sellers.set(slug, child);
    child.on('close', () => sellers.delete(slug));
  }
  for (let n = 0; n < 20 && !await answers(url, 1000); n += 1) await wait(1000);
}

let latest = 0;
async function openTool(tool, slug) {

  if (!/^[a-z0-9-]*$/.test(slug)) return;
  const url = address(tool, slug);
  const name = tool === 'sales' ? `sales-${slug}` : tool;
  closeTool();
  const mine = latest;
  if (!url) return;
  if (tool === 'sales') await startSales(slug, url);
  const running = await answers(url);
  if (mine !== latest) return; // you opened something else while this was starting
  let view = views.get(name);
  if (view && (!running || view.missing)) { view.webContents.close(); views.delete(name); view = null; }
  if (!view) {
    const store = session.fromPartition(`persist:tool-${name}`);
    view = new WebContentsView({ webPreferences: { ...safe, session: store } });
    view.missing = !running;
    views.set(name, view);
    if (running) {
      guard(view.webContents, () => url);
      view.webContents.loadURL(await prepare(tool, slug, url, store)).catch(() => {});
    } else {
      view.webContents.loadFile(join(here, 'missing.html'), { query: { tool, slug, repo: repo() } });
    }
  }
  open = name;
  window.contentView.addChildView(view);
  place();
  view.webContents.focus();
}

// ---- Starting and stopping ----

const say = (line) => { if (window && !window.isDestroyed() && window.webContents.getURL() === SETUP) window.webContents.send('line', String(line).slice(0, 400)); };

async function state() {
  const folder = repo();
  return { repo: folder, docker: await dockerExists(), dockerRuns: await dockerRuns(), python: await findPython(), running: Boolean(folder) && await answers(`${hub()}/health`),
    ready: Boolean(folder) && existsSync(join(folder, '.ge/state.json')),
    postiz: address('posts'), steps: address('steps'), busy };
}

async function once(action) {
  if (busy) throw new Error('Something is already running. Wait until it finishes.');
  busy = true;
  try { return await action(); } finally { busy = false; }
}

const ge = async (...args) => run(await findPython(), ['ge.py', ...args], repo(), say);

const start = () => once(async () => {
  if (!repo()) throw new Error('Choose the growth-engine folder first.');
  if (!await findPython()) throw new Error('Python 3.12 or newer is missing. Install it from python.org, then try again.');
  if (!await dockerRuns()) {
    if (!await dockerExists()) throw new Error('Docker Desktop is missing. Install it from docker.com, then try again.');
    say('Opening Docker Desktop');
    if (process.platform === 'darwin') await run('open', ['-a', 'Docker'], repo(), say);
    for (let n = 0; n < 60 && !await dockerRuns(); n += 1) await wait(3000);
    if (!await dockerRuns()) throw new Error('Docker did not start. Open Docker Desktop yourself, then try again.');
  }
  await ge('init');
  await run('docker', ['compose', 'up', '-d', '--build'], repo(), say);
  say('Waiting for Baserow. The first time takes a few minutes.');
  for (let n = 0; ; n += 1) {
    if (await answers(`${address('data')}/api/_health/`, 5000)) {
      try { await ge('setup'); break; } catch (error) { if (n > 60) throw error; }
    } else if (n > 120) throw new Error('Baserow did not start. Look in Docker Desktop to see why.');
    await wait(5000);
  }
  await ge('brands');
  // The workflow goes in once, and again after an update. n8n starts again to see it.
  const mark = join(repo(), '.ge/workflow-installed'), version = () => (existsSync(mark) ? readFileSync(mark, 'utf8') : '');
  const before = version();
  for (let n = 0; ; n += 1) {
    try { await ge('install', '--once'); break; } catch (error) { if (n > 20) throw error; await wait(5000); }
  }
  if (version() !== before) {
    await run('docker', ['compose', 'restart', 'n8n'], repo(), say);
    say('The workflow is in n8n, switched off. Open Workflows, run it once by hand, then publish it.');
  }
  for (let n = 0; n < 30 && !await answers(`${hub()}/health`); n += 1) await wait(2000);
  await keepPower();
  await enter();
});

/** Parts sleep when nobody needs them. This small helper goes on when you close the window, so your scheduled posts still go out. A second one stops by itself. */
async function keepPower() {
  const python = await findPython();
  if (python) spawn(python, ['ge.py', 'power'], { cwd: repo(), env, detached: true, stdio: 'ignore' }).on('error', () => {}).unref();
}

const stop = () => once(() => run('docker', ['compose', '--profile', 'makers', '--profile', 'clips', '--profile', 'crm', 'stop'], repo(), say));

/** Opens your screens, already signed in. */
async function enter() {
  const key = settings().DASHBOARD_KEY;
  if (!key) await ge('init');
  const answer = await window.webContents.session.fetch(`${hub()}/api/sign-in`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key: settings().DASHBOARD_KEY }) });
  if (!answer.ok) throw new Error((await answer.json()).error);
  await window.loadURL(`${hub()}/`);
}

async function home() {
  closeTool();
  if (repo() && existsSync(join(repo(), '.ge/state.json')) && await answers(`${hub()}/health`)) {
    await keepPower();
    try { return await enter(); } catch { /* the start screen explains what to do */ }
  }
  await window.loadURL(SETUP);
}

handle('state', 'setup', state);
handle('start', 'setup', start);
handle('stop', 'setup', stop);
handle('enter', 'setup', enter);
handle('link-nod', 'setup', () => once(() => ge('nod-setup')));
handle('nod-key', 'setup', () => ({ address: nod(), key: readEnv(nodFile()).NOD_AUTH_TOKEN || '' }));
handle('visit', 'setup', (url) => { if (/^https:\/\/|^http:\/\/localhost:\d+/.test(url)) shell.openExternal(url); });
handle('folder', 'setup', async () => {
  const { filePaths } = await dialog.showOpenDialog(window, { title: 'Choose the growth-engine folder', properties: ['openDirectory'] });
  if (!filePaths[0]) return;
  if (!isRepo(filePaths[0])) throw new Error('This is not the growth-engine folder. It should have ge.py inside.');
  remember(filePaths[0]);
});
handle('open', 'hub', openTool);
handle('close', 'hub', closeTool);
handle('setup', 'hub', () => { closeTool(); return window.loadURL(SETUP); });

function menu() {
  const template = [
    { role: 'appMenu' }, { role: 'editMenu' },
    { label: 'View', submenu: [
      { label: 'Reload', accelerator: 'CmdOrCtrl+R', click: () => (open ? views.get(open).webContents : window.webContents).reload() },
      { label: 'My workspaces', accelerator: 'CmdOrCtrl+1', click: home }, { label: 'Start screen', accelerator: 'CmdOrCtrl+,', click: () => { closeTool(); window.loadURL(SETUP); } },
      { type: 'separator' }, { role: 'togglefullscreen' }] },
    { role: 'windowMenu' },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function create() {
  window = new BrowserWindow({ width: 1380, height: 880, minWidth: 940, minHeight: 600, title: 'Growth Engine', titleBarStyle: 'hiddenInset', backgroundColor: nativeTheme.shouldUseDarkColors ? '#0a0a0a' : '#ffffff',
    webPreferences: { ...safe, preload: join(here, 'preload.cjs'), partition: 'persist:growth' } });
  guard(window.webContents, hub);
  if (repo() && !remembered()) remember(repo()); // so the app still finds it after you move it to Applications
  window.on('resize', place);
  window.on('closed', () => { window = null; for (const view of views.values()) view.webContents?.close(); views.clear(); open = ''; });
  home();
}

if (!app.requestSingleInstanceLock()) app.quit();
app.on('second-instance', () => window?.focus());
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
app.on('will-quit', () => { for (const child of sellers.values()) child.kill('SIGINT'); });
app.on('activate', () => { if (!window) create(); });
app.whenReady().then(() => { menu(); create(); });
