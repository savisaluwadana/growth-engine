// The screens of Growth Engine. Text from the internet is always added as text, never as HTML.
const app = window.growthApp || null; // only inside the Mac app
const $ = (id) => document.getElementById(id);
let spaces = [], tools = {}, ports = {}, slug = '', view = 'today', data = null, filter = 'waiting', timer = 0;

function h(tag, attributes, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (name === 'value') node.value = value;
    else node.setAttribute(name, value === true ? '' : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false && c !== ''));
  return node;
}

/** An icon from icons.js. The words next to it say what it means. */
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  for (const [key, value] of Object.entries({ class: 'icon', viewBox: '0 0 24 24', 'aria-hidden': 'true' })) svg.setAttribute(key, value);
  for (const [tag, attributes] of window.ICONS[name]) {
    const part = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attributes)) part.setAttribute(key, value);
    svg.append(part);
  }
  return svg;
}

// A rented server switches off when you are away, so it hears whether you touched the screen in the last 5 minutes.
let touched = Date.now();
for (const event of ['pointerdown', 'keydown', 'wheel', 'touchstart']) addEventListener(event, () => { touched = Date.now(); }, { passive: true });

async function api(path, body) {
  const here = Date.now() - touched < 300000 && document.visibilityState === 'visible' ? { 'X-Here': '1' } : {};
  const answer = await fetch(`/api/${path}`, body ? { method: 'POST', headers: { 'Content-Type': 'application/json', ...here }, body: JSON.stringify(body) } : { headers: here })
    .catch(() => { throw new Error(server ? 'The server is off. Open your start link to wake it.' : 'The platform does not answer. Is it running?'); });
  const result = await answer.json().catch(() => ({ error: 'The platform gave no clear answer.' }));
  if (answer.status === 401 && path !== 'sign-in') { signIn(); throw new Error(''); }
  if (!answer.ok) throw new Error(result.error);
  return result;
}

let clear = 0;
function toast(text) {
  $('toast').textContent = text;
  clearTimeout(clear);
  clear = setTimeout(() => { $('toast').textContent = ''; }, 5000);
}

const button = (label, action, look, more) => h('button', { type: 'button', class: look ? `button ${look === true ? 'main' : look}` : 'button', ...more, async onclick(event) {
  const self = event.currentTarget;
  self.disabled = true;
  try { await action(); } catch (error) { if (error.message) toast(error.message); } finally { self.disabled = false; }
} }, label);

// ---- Black and white, light or dark. Each workspace keeps its own colour on its mark. ----

const light = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4));
  return .2126 * r + .7152 * g + .0722 * b;
};
const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
const readable = (wanted, on) => (contrast(wanted, on) >= 4.5 ? wanted : contrast('#ffffff', on) > contrast('#0a0a0a', on) ? '#ffffff' : '#0a0a0a');

const darkMac = matchMedia('(prefers-color-scheme: dark)');
let theme = 'system';
try { theme = localStorage.getItem('theme') || 'system'; } catch { /* the choice is then not remembered */ }
function dress() { document.documentElement.dataset.theme = theme === 'system' ? (darkMac.matches ? 'dark' : 'light') : theme; }
darkMac.addEventListener('change', dress);
dress();

function mark(space) {
  const node = h('span', { class: 'mark', 'aria-hidden': 'true' }, space.name.trim()[0].toUpperCase());
  node.style.setProperty('--brand', space.look.accent);
  node.style.setProperty('--on-brand', readable(space.look.background, space.look.accent));
  return node;
}

// ---- Side panel ----

const VIEWS = [['today', 'Dashboard'], ['ideas', 'Ideas'], ['research', 'Research'], ['leads', 'Leads'], ['results', 'Results'], ['settings', 'Settings'], ['activity', 'Activity'], ['tables', 'Data'], ['connections', 'Connections']];
const TOOLS = [['chat', 'Chat with Nod'], ['posts', 'Posts and calendar'], ['sales', 'Sales emails'], ['crm', 'Customers'], ['steps', 'n8n']];

function rail(open) {
  const space = spaces.find((s) => s.slug === slug);
  const count = (n, quiet) => (n ? h('span', { class: quiet ? 'count quiet' : 'count', 'aria-label': `${n} waiting` }, String(n)) : null);
  const link = (id, label, n, current, action, quiet) => h('li', {}, h('button', { type: 'button', class: 'link', 'aria-current': current ? 'page' : null, onclick: action }, icon(id), h('span', { class: 'name' }, label), count(n, quiet)));
  const choose = (action) => () => { menu.hidePopover(); action(); };
  const menu = h('div', { id: 'menu', popover: 'auto' },
    spaces.map((s) => h('button', { type: 'button', class: 'link', 'aria-current': s.slug === slug ? 'true' : null, onclick: choose(() => go(s.slug, view)) }, mark(s), h('span', { class: 'name' }, s.name + (s.active ? '' : ' (off)')), count(s.waiting, true))),
    h('hr'), h('button', { type: 'button', class: 'link', onclick: choose(newWorkspace) }, icon('plus'), h('span', { class: 'name' }, 'New workspace')));
  $('rail').replaceChildren(
    app ? h('div', { class: 'drag' }) : '',
    h('button', { type: 'button', class: 'switch', popovertarget: 'menu', 'aria-label': `Workspace: ${space.name}. Change it` }, mark(space), h('b', {}, space.name), icon('switch')), menu,
    h('ul', {}, VIEWS.slice(0, -3).map(([id, label]) => link(id, label, id === 'today' ? space.waiting : id === 'research' ? space.new_findings : 0, !open && id === view, () => go(slug, id), id === 'research'))),
    h('div', {}, h('div', { class: 'group' }, 'All workspaces'), h('ul', {}, VIEWS.slice(-3).map(([id, label]) => link(id, label, 0, !open && id === view, () => go(slug, id))))),
    h('div', {}, h('div', { class: 'group' }, 'Tools'), h('ul', {}, TOOLS.filter(([id]) => (server ? tools[id] : !['crm', 'steps'].includes(id) || tools[id])).map(([id, label]) => link(id, label, 0, open === id, () => openTool(id))))),
    h('div', { class: 'foot', role: 'group', 'aria-label': 'Appearance' }, [['light', 'Light'], ['dark', 'Dark'], ['system', 'Same as this computer']].map(([id, label]) => h('button', { type: 'button', title: label, 'aria-label': label, 'aria-pressed': String(theme === id), onclick() {
      theme = id;
      try { localStorage.setItem('theme', id); } catch { /* fine */ }
      dress(); rail(open);
    } }, icon(id)))),
  );
}

function openTool(id) {
  const address = id === 'chat' ? 'http://localhost:4310' : id === 'sales' ? (ports[slug] ? `http://localhost:${ports[slug]}` : '') : tools[id];
  if (id === 'sales' && !address) return toast('Sales emails are not set up for this workspace yet. See docs/outreach.md.');
  const part = PART[id];
  if (!part) return showTool(id, address);
  api(`wake/${part}`, { app: Boolean(app) }).then((now) => (now.ready ? showTool(id, address) : starting(id, address, now)), (error) => error.message && toast(error.message));
}

// These tools sleep when nobody needs them. While you look at one inside the app, it stays awake.
const PART = { posts: 'posting', steps: 'n8n', crm: 'crm' };
let using = 0;
function showTool(id, address) {
  clearInterval(using);
  if (!app) return window.open(address, '_blank', 'noopener');
  app.open(id, slug); rail(id);
  if (PART[id]) using = setInterval(() => api(`wake/${PART[id]}`, { app: true, again: true }).catch(() => {}), 300000);
}

/** Shown while a sleeping tool wakes up. It opens by itself when it is ready. */
function starting(id, address, now) {
  app?.close(); clearTimeout(timer);
  const place = h('div', { class: 'wake' }, h('h1', {}, `${now.name} is waking up`), h('p', {}, `It slept to keep your memory free. It usually needs ${now.starts < 90 ? `about ${Math.max(5, Math.round(now.starts / 5) * 5)} seconds` : `about ${Math.round(now.starts / 60)} minutes`}. The very first time it also has to download.`), h('div', { class: 'load', role: 'progressbar', 'aria-label': 'Starting' }, h('i')), button('Go back', () => load()));
  $('page').replaceChildren(place); rail(id);
  const look = async () => {
    if (!place.isConnected) return;
    const next = await api(`wake/${PART[id]}`, { app: Boolean(app), again: true }).catch(() => null);
    if (!place.isConnected) return;
    if (!next?.ready) return setTimeout(look, 3000);
    if (app) { load().then(() => showTool(id, address)); return; }
    place.replaceChildren(h('h1', {}, `${now.name} is ready`), h('div', { class: 'does' }, button(`Open ${now.name}`, () => { showTool(id, address); load(); }, true)));
  };
  setTimeout(look, 3000);
}

function go(space, page) {
  clearInterval(using);
  app?.close();
  const next = `#/${space}/${page}`;
  if (location.hash === next) load(); else location.hash = next;
}

// ---- Loading ----

let server = false;
async function load() {
  clearTimeout(timer);
  const all = await api('workspaces');
  spaces = all.workspaces; tools = all.tools; server = all.server; ports = all.sales;
  const [, wanted, page] = location.hash.split('/');
  const next = spaces.find((s) => s.slug === wanted) || spaces.find((s) => s.active) || spaces[0];
  if (next.slug !== slug) { data = null; numbers = null; }
  slug = next.slug;
  view = VIEWS.some(([id]) => id === page) ? page : 'today';
  document.body.className = app ? 'mac' : '';
  document.title = `${next.name}: Growth Engine`;
  rail();
  if (view === 'settings') return settings();
  if (view === 'connections') return connections();
  if (view === 'activity') return activity();
  if (view === 'tables') return tables();
  data = await api(`workspace/${slug}`);
  draw();
  // Look again while something is being made, but never while you are typing.
  const busy = data.briefs.some((b) => b.status === 'approved') || data.research?.state === 'running';
  if (busy) timer = setTimeout(() => (document.querySelector('dialog[open]') || /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) ? (timer = setTimeout(show, 15000)) : show()), 15000);
}
const show = () => load().catch((error) => error.message && problem(error.message));

function problem(text) {
  $('page').replaceChildren(h('div', { class: 'top' }, h('div', {}, h('h1', {}, 'This did not load'), h('p', {}, text))),
    h('div', {}, button('Try again', load, true), app ? [' ', button('Open the start screen', () => app.setup())] : null));
}

const head = (title, text, ...actions) => h('div', { class: 'top' }, h('div', {}, h('h1', {}, title), text ? h('p', {}, text) : null), h('div', { class: 'does' }, actions));
const nothing = (words, action) => h('div', { class: 'empty' }, h('p', {}, words), action);
const list = (title, rows, empty, action) => h('section', {}, title ? h('h2', {}, title) : null, rows.length ? h('div', { class: 'rows' }, rows) : nothing(empty, action));

function draw() {
  $('page').replaceChildren(...{ today, ideas, research, leads, results }[view]().flat(3).filter(Boolean));
}

// ---- Ideas ----

const FORMAT = { text: 'Text post', image: 'Picture', carousel: 'Carousel', video: 'Video', clips: 'Clips from a long video' };
const VISUALS = { design: 'Brand design (free)', pictures: 'AI pictures (paid)', clip: 'Opens with an AI video (paid)' };
const WRITERS = { model: 'AI model, by itself', app: 'Claude Code or Codex, when I ask' };
const STATUS = { draft: 'Waiting for you', approved: 'Being made', drafted: 'In Postiz', error: 'Needs a fix', rejected: 'Rejected' };

const media = (file, controls) => (file.video ? h('video', { src: file.path + (controls ? '' : '#t=2'), controls, preload: 'metadata', muted: !controls, playsinline: true })
  : h('img', { src: file.path, alt: 'Slide', loading: 'lazy' }));

async function decide(brief, choice, done, why) {
  await api(`decide-brief/${slug}`, { id: brief.id, choice, why });
  $('dialog').close();
  toast(done);
  await load();
}

/** A reason is optional, but the AI reads it before it writes again. */
function reject(b) {
  const why = text('why', 'What is wrong with it?', '', 'You can leave this empty. The AI reads it before it writes the next one.', { maxlength: 200, autocomplete: 'off' });
  dialog('Reject this idea', false, h('form', { async onsubmit(event) {
    event.preventDefault();
    try { await decide(b, 'reject', 'Rejected.', event.currentTarget.elements.why.value); } catch (error) { toast(error.message); }
  } }, h('p', {}, b.title), why, h('div', { class: 'end' }, button('Cancel', () => $('dialog').close()), h('button', { class: 'button main' }, 'Reject'))));
}

function ideaButtons(b, small) {
  const out = [];
  if (['draft', 'error', 'rejected'].includes(b.status)) out.push(button('Approve', () => decide(b, 'approve', 'Approved. It is being made now.'), b.status !== 'rejected'));
  if (['draft', 'error'].includes(b.status)) out.push(button('Edit', () => editIdea(b)));
  if (['draft', 'error', 'approved'].includes(b.status)) out.push(button('Reject', () => reject(b), small ? 'plain' : ''));
  if (b.status === 'rejected') out.push(button('Bring back', () => decide(b, 'restore', 'Back in your list.')));
  if (small && b.status === 'drafted') out.push(button('Look', () => look(b)), button('Open in Postiz', () => openTool('posts'), 'plain'));
  return out;
}

const stateOf = (b) => h('span', { class: `state ${b.status}` }, b.status === 'approved' ? (b.format !== 'text' && b.making ? 'Making the files' : 'Writing the captions') : STATUS[b.status]);
const about = (b) => [h('p', {}, b.angle || b.source_video), b.note ? h('p', { class: b.status === 'error' ? 'bad' : 'say' }, b.note) : null];

/** One line, for the list on Today. */
const idea = (b) => h('article', { class: 'row pictured' },
  b.files.length ? h('button', { type: 'button', class: 'thumb', 'aria-label': `Look at ${b.title}`, onclick: () => look(b) }, media(b.files[0])) : h('span', { class: 'thumb', 'aria-hidden': 'true' }, icon(b.format)),
  h('div', {}, h('h3', {}, b.title), h('div', { class: 'facts' }, stateOf(b), h('span', {}, FORMAT[b.format]), b.visuals !== 'design' ? h('span', {}, b.visuals === 'clip' ? 'AI video opening' : 'AI pictures') : null, b.by_app ? h('span', {}, 'Made by your AI app') : null, b.files.length > 1 ? h('span', {}, `${b.files.length} slides`) : null), about(b)),
  h('div', { class: 'does' }, ideaButtons(b, true)));

/** One card, for Ideas, where the pictures matter most. */
const card = (b) => h('article', { class: 'card' },
  b.files.length ? h('button', { type: 'button', class: b.files.length > 1 ? 'stage many' : 'stage', 'aria-label': `Look at ${b.title}`, onclick: () => look(b) }, b.files.slice(0, 3).map((f) => media(f))) : h('div', { class: 'stage blank' }, icon(b.format)),
  h('div', { class: 'body' }, h('div', { class: 'facts' }, stateOf(b), h('span', {}, FORMAT[b.format]), b.visuals !== 'design' ? h('span', {}, b.visuals === 'clip' ? 'AI video opening' : 'AI pictures') : null, b.by_app ? h('span', {}, 'Made by your AI app') : null), h('h3', {}, b.title), about(b)),
  h('div', { class: 'does' }, ideaButtons(b, true)));

function look(b) {
  const clip = b.files.some((f) => f.path.includes('/clip-'));
  dialog(b.title, true,
    b.files.length ? h('div', { class: 'reel' }, b.files.map((f) => media(f, true))) : null,
    b.captions.length ? h('div', { class: 'rows' }, b.captions.map((c) => h('div', { class: 'row' }, h('div', {}, h('h3', {}, c.channel), h('p', { class: 'say' }, c.text || 'Not written yet.'))))) : null,
    h('div', { class: 'end' }, b.status === 'drafted' ? button('Open in Postiz', () => { $('dialog').close(); openTool('posts'); }, true) : ideaButtons(b),
      b.files.length && !clip && ['draft', 'error'].includes(b.status) ? button('Make it again', () => decide(b, 'remake', 'It will be made again.')) : null));
}

function editIdea(b = { format: 'carousel' }) {
  const field = (name) => form.elements[name];
  const form = h('form', { method: 'dialog', async onsubmit(event) {
    event.preventDefault();
    try {
      await api(`brief/${slug}`, { id: b.id, title: field('title').value, format: field('format').value, visuals: field('visuals').value, angle: field('angle').value, offer: field('offer').value,
        source_video: field('source_video').value, may_use: field('may_use').checked });
      $('dialog').close();
      toast('Saved. Approve it when you are ready.');
      await load();
    } catch (error) { form.querySelector('.problem').textContent = error.message; }
  } },
  text('title', 'Title', b.title),
  choose('format', 'What to make', Object.entries(FORMAT), b.format, { onchange: turn }),
  h('div', { id: 'seen', class: data.paid || (b.visuals || 'design') !== 'design' ? null : 'off' }, choose('visuals', 'Pictures', Object.entries(VISUALS), b.visuals || 'design'), h('small', {}, 'Paid ones use the service under Connections, up to the monthly limit of this workspace.')),
  h('div', { id: 'long', class: 'field' }, h('label', { for: 'f-source_video' }, 'Link of the long video'), h('input', { id: 'f-source_video', name: 'source_video', type: 'url', value: b.source_video || '' }),
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'may_use', checked: b.may_use }), 'This video is mine, or I have permission to use it')),
  area('angle', 'What should it tell people?', b.angle, 'Start with their problem, then the useful part.'),
  text('offer', 'What should they do next?', b.offer, 'Leave this empty to use the usual offer.'),
  h('div', { class: 'end' }, h('span', { class: 'problem', role: 'alert' }), button('Cancel', () => $('dialog').close()), h('button', { class: 'button main' }, 'Save')));
  function turn() {
    const what = field('format').value;
    form.querySelector('#long').hidden = what !== 'clips';
    form.querySelector('#seen').hidden = ['text', 'clips'].includes(what);
    const opening = field('visuals').querySelector('[value=clip]');
    opening.disabled = what !== 'video';
    if (opening.disabled && field('visuals').value === 'clip') field('visuals').value = 'design';
  }
  dialog(b.id ? 'Edit idea' : 'New idea', false, form);
  turn();
}

const addIdea = (main) => h('button', { type: 'button', class: main ? 'button main' : 'button', onclick: () => editIdea() }, icon('plus'), 'New idea');

function ideas() {
  const groups = { waiting: ['draft', 'error'], making: ['approved'], ready: ['drafted'], rejected: ['rejected'] };
  const names = { waiting: 'Waiting for you', making: 'Being made', ready: 'In Postiz', rejected: 'Rejected' };
  const found = data.briefs.filter((b) => groups[filter].includes(b.status));
  const empty = { waiting: 'Nothing is waiting. Add an idea, or ask Penny in Nod for some.', making: 'Nothing is being made right now.', ready: 'Approved ideas appear here when their drafts are in Postiz.', rejected: 'You have not rejected anything.' };
  return [head('Ideas', 'Approve an idea and the platform makes it. It then waits in Postiz until you schedule it.', addIdea(true)),
    h('div', { class: 'tabs' }, Object.entries(names).map(([id, label]) => h('button', { type: 'button', 'aria-pressed': String(filter === id), onclick() { filter = id; draw(); } },
      label, h('span', {}, String(data.briefs.filter((b) => groups[id].includes(b.status)).length))))),
    h('section', {}, found.length ? h('div', { class: 'cards' }, found.map(card)) : nothing(empty[filter], filter === 'waiting' ? addIdea() : null))];
}

// ---- Research ----

const web = (address) => /^https?:\/\//.test(address);
function finding(f) {
  const choose = (choice, done) => async () => { await api(`decide-finding/${slug}`, { id: f.id, choice }); toast(done); await load(); };
  return h('article', { class: 'row' },
    h('div', {}, h('h3', {}, f.title), h('div', { class: 'facts' }, [SOURCE[f.platform] || f.platform, f.seen_on, f.engagement].filter(Boolean).map((x) => h('span', {}, x))), f.summary ? h('p', {}, f.summary) : null,
      web(f.source) ? h('a', { href: f.source, target: '_blank', rel: 'noopener noreferrer' }, 'Open the source') : null),
    h('div', { class: 'does' }, f.status === 'new' ? [button('Keep', choose('accepted', 'Kept.'), true), button('Drop', choose('rejected', 'Dropped.'), 'plain')]
      : [button('Use for an idea', () => editIdea({ title: f.title.slice(0, 120), format: 'carousel', angle: f.summary })), button('Drop', choose('rejected', 'Dropped.'), 'plain')]));
}

function research() {
  const topic = h('input', { 'aria-label': 'What to search for', placeholder: 'For example: shop owners tired of answering messages at night' });
  const state = data.research?.state;
  return [head('Research', 'What people said in public posts in the last 30 days. Keep what is useful, and the agents will use it.'),
    h('form', { class: 'search', async onsubmit(event) {
      event.preventDefault();
      try { toast((await api(`research/${slug}`, { topic: topic.value })).message.split('.')[0] + '. New findings appear here.'); await load(); } catch (error) { toast(error.message); }
    } }, topic, h('button', { class: 'button main', disabled: state === 'running' }, state === 'running' ? 'Searching' : 'Search')),
    state?.startsWith('failed') ? h('p', { class: 'problem' }, `The last search ${state}`) : null,
    list('New', data.findings.filter((f) => f.status === 'new').map(finding), 'No new findings. Search for something above, or ask Scout in Nod.'),
    list('Kept', data.findings.filter((f) => f.status === 'accepted').map(finding), 'Findings you keep appear here.')];
}

// ---- Leads and results ----

function lead(l) {
  return h('article', { class: 'row' },
    h('div', {}, h('h3', {}, l.company ? `${l.name}, ${l.company}` : l.name), h('div', { class: 'facts' }, [l.stage, l.intent.replaceAll('_', ' '), l.meeting && `Meeting ${l.meeting.replace('T', ' ').slice(0, 16)}`].filter(Boolean).map((x) => h('span', {}, x.replace(/^./, (c) => c.toUpperCase())))),
      l.reply ? h('p', { class: 'say' }, l.reply) : null),
    h('div', { class: 'does' }, l.needs_you ? [button('Answer in Sellbird', () => openTool('sales'), true), button('Done', async () => { await api(`lead-done/${slug}`, { id: l.id }); toast('Marked as done.'); await load(); })] : null));
}

const leads = () => [head('Leads', 'People from Sellbird. It drafts the answers, and you approve them there.', ports[slug] ? button('Open Sellbird', () => openTool('sales')) : null),
  list('Waiting for you', data.leads.filter((l) => l.needs_you).map(lead), 'Nobody is waiting for an answer.'),
  list('Everyone', data.leads.filter((l) => !l.needs_you).map(lead), ports[slug] ? 'New people appear here when Sellbird finds them.' : 'Sellbird is not set up for this workspace yet. See docs/outreach.md.')];

const number = (value) => Math.round(value).toLocaleString();
function results() {
  const most = Math.max(1, ...data.results.map((r) => r.views));
  const bar = (r) => { const node = h('div', { class: 'bar', 'aria-hidden': 'true' }, h('i')); node.firstChild.style.setProperty('--part', `${(r.views / most) * 100}%`); return node; };
  return [head('Results', 'The latest numbers for each published post, most viewed first. They update once a day.'),
    data.results.length ? h('div', { class: 'rows' }, h('table', {}, h('thead', {}, h('tr', {}, ['Post', 'Views', 'Clicks', 'Replies', 'Likes'].map((name) => h('th', { scope: 'col' }, name)))),
      h('tbody', {}, data.results.map((r) => h('tr', {}, h('td', {}, h('h3', {}, r.title), r.caption ? h('div', { class: 'facts' }, r.caption.slice(0, 140)) : null, bar(r)), ['views', 'clicks', 'replies', 'likes'].map((k) => h('td', {}, number(r[k]))))))))
      : nothing('Numbers appear a day after your first post goes out.')];
}

// ---- Dashboard ----

const METRICS = { views: 'Views', clicks: 'Clicks', replies: 'Replies', likes: 'Likes' };
const CHANNEL = { instagram: 'Instagram', facebook: 'Facebook', linkedin: 'LinkedIn', 'linkedin-page': 'LinkedIn page', x: 'X', threads: 'Threads', youtube: 'YouTube', tiktok: 'TikTok', bluesky: 'Bluesky', mastodon: 'Mastodon' };
let numbers = null, range = 30, metric = 'views', asTable = false;

/** One bar per row, longest first. All bars mean the same thing, so they have one colour. */
function bars(rows) {
  const most = Math.max(1, ...rows.map((r) => r[1]));
  return h('div', { class: 'bars' }, rows.sort((a, b) => b[1] - a[1]).map(([label, value]) => {
    const line = h('i');
    line.style.setProperty('--part', `${(value / most) * 100}%`);
    return h('div', { class: 'barline' }, h('span', {}, label), h('div', { class: 'track' }, line), h('b', {}, number(value)));
  }));
}

function ceiling(value) {
  const step = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return Math.max(4, (value < 40 ? [1, 2, 4, 6, 8, 10] : [1, 1.2, 1.6, 2, 3, 4, 5, 6, 8, 10]).map((n) => n * step).find((n) => n >= value));
}

/** New views per day, or per week for 90 days. */
function chart(days, from) {
  const wide = range === 90 ? 7 : 1, columns = [];
  for (let n = days.length; n > 0; n -= wide) columns.unshift({ at: Math.max(0, n - wide), value: days.slice(Math.max(0, n - wide), n).reduce((a, b) => a + b, 0) });
  const high = ceiling(Math.max(...columns.map((c) => c.value)));
  const date = (n, full) => new Date(from.getTime() + n * 864e5).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...(full ? { weekday: 'short' } : {}), timeZone: 'UTC' });
  const name = (c) => (wide === 1 ? date(c.at, true) : `${date(c.at)} to ${date(Math.min(days.length, c.at + wide) - 1)}`);
  if (asTable) return h('div', { class: 'rows short' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, wide === 1 ? 'Day' : 'Week'), h('th', { scope: 'col' }, METRICS[metric]))), h('tbody', {}, [...columns].reverse().map((c) => h('tr', {}, h('td', {}, name(c)), h('td', {}, number(c.value)))))));
  const tip = h('div', { class: 'tip', hidden: true });
  const area = h('div', { class: 'columns', onpointerleave() { tip.hidden = true; } }, columns.map((c, n) => {
    const column = h('i'), at = (n + .5) / columns.length;
    column.style.setProperty('--part', `${(c.value / high) * 100}%`);
    const show = () => { tip.hidden = false; tip.replaceChildren(h('b', {}, `${number(c.value)} ${METRICS[metric].toLowerCase()}`), h('span', {}, name(c))); tip.style.setProperty('--at', `${at * 100}%`); tip.dataset.side = at > .8 ? 'left' : at < .2 ? 'right' : ''; };
    return h('div', { tabindex: 0, 'aria-label': `${name(c)}: ${number(c.value)}`, onpointerenter: show, onfocus: show, onblur() { tip.hidden = true; } }, column);
  }));
  const middle = Math.floor(columns.length / 2);
  return h('div', { class: 'chart' }, h('div', { class: 'plot' }, [high, high / 2, 0].map((v) => h('div', { class: 'grid' }, h('span', {}, number(v)))), area, tip),
    h('div', { class: 'dates' }, [0, middle, columns.length - 1].map((n) => h('span', {}, date(n === columns.length - 1 ? days.length - 1 : columns[n].at)))));
}

/** One sentence about what does better than usual, only when there are enough posts to say so. */
function lesson(live) {
  if (live.length < 6) return null;
  const mean = (list) => list.reduce((a, p) => a + p.total, 0) / list.length, usual = mean(live);
  const found = ['format', 'channel'].flatMap((by) => [...new Set(live.map((p) => p[by]))].filter(Boolean).map((kind) => ({ by, kind, posts: live.filter((p) => p[by] === kind) })))
    .filter((g) => g.posts.length >= 3 && g.posts.length < live.length).map((g) => ({ ...g, times: mean(g.posts) / (usual || 1) })).sort((a, b) => b.times - a.times)[0];
  if (!found || found.times < 1.3) return null;
  return h('div', { class: 'notice lesson' }, icon('results'), h('p', {}, `${found.by === 'format' ? `Posts made as "${FORMAT[found.kind].toLowerCase()}"` : `Posts on ${CHANNEL[found.kind] || found.kind}`} get ${found.times.toFixed(1)} times the ${metric} of your average post, over ${found.posts.length} posts. Make more of these.`), button('New idea', () => editIdea({ format: found.by === 'format' ? found.kind : 'carousel' })));
}

function performance() {
  const box = h('section', { class: 'performance' });
  const paint = () => {
    const column = Object.keys(METRICS).indexOf(metric) + 2, all = numbers.gains;
    const sum = (index, from, to) => all.reduce((n, g) => (g[0] >= from && g[0] < to ? n + g[index] : n), 0);
    const compare = (index) => {
      const now = sum(index, 0, range), before = sum(index, range, range * 2);
      if (!before) return now ? 'No earlier numbers yet' : 'Nothing yet';
      const change = Math.round((now / before - 1) * 100);
      return change ? `${change > 0 ? 'Up' : 'Down'} ${Math.abs(change).toLocaleString()}% on the ${range} days before` : `Same as the ${range} days before`;
    };
    const days = Array(range).fill(0), posts = {};
    for (const g of all) if (g[0] < range) { days[range - 1 - g[0]] += g[column]; posts[g[1]] = (posts[g[1]] || 0) + g[column]; }
    const live = Object.entries(numbers.posts).filter(([id, p]) => p.first < range || posts[id]).map(([id, p]) => ({ ...p, total: posts[id] || 0 })).sort((a, b) => b.total - a.total);
    const group = (by, names) => bars(Object.entries(live.reduce((out, p) => { const name = names[p[by]] || p[by] || 'Other'; out[name] = (out[name] || 0) + p.total; return out; }, {})));
    const first = new Date(new Date(`${numbers.today}T00:00:00Z`).getTime() - (range - 1) * 864e5);
    box.replaceChildren(
      h('div', { class: 'title' }, h('h2', {}, 'Performance'), h('div', { class: 'pick', role: 'group', 'aria-label': 'Time' }, [7, 30, 90].map((n) => h('button', { type: 'button', 'aria-pressed': String(range === n), onclick() { range = n; paint(); } }, `${n} days`)))),
      all.length ? '' : h('p', { class: 'soft gap' }, 'The numbers start a day after your first post goes out. Until then everything here is 0.'),
      h('div', { class: 'strip tiles' }, Object.entries(METRICS).map(([id, label], n) => h('button', { type: 'button', 'aria-pressed': String(metric === id), onclick() { metric = id; paint(); } }, h('span', {}, label), h('b', {}, number(sum(n + 2, 0, range))), h('small', {}, compare(n + 2))))),
      ...(all.length ? [h('div', { class: 'title' }, h('h3', {}, `New ${METRICS[metric].toLowerCase()} per ${range === 90 ? 'week' : 'day'}`), button(asTable ? 'Show as chart' : 'Show as table', () => { asTable = !asTable; paint(); }, 'plain')), chart(days, first),
        lesson(live) || '',
        h('div', { class: 'halves' }, h('div', {}, h('h3', {}, `${METRICS[metric]} by channel`), group('channel', CHANNEL)), h('div', {}, h('h3', {}, `${METRICS[metric]} by format`), group('format', FORMAT))),
        h('div', { class: 'title' }, h('h2', {}, 'Best posts'), button('All posts', () => go(slug, 'results'), 'plain')),
        h('div', { class: 'rows' }, live.slice(0, 5).map((p) => h('div', { class: 'row pictured small' }, h('span', { class: 'thumb' }, p.files.length ? media(p.files[0]) : icon(p.format || 'text')),
          h('div', {}, h('h3', {}, p.title), h('div', { class: 'facts' }, [CHANNEL[p.channel] || p.channel, FORMAT[p.format]].filter(Boolean).map((x) => h('span', {}, x)))), h('b', { class: 'big' }, number(p.total)))))] : []),
      numbers.ventures.length > 1 ? h('div', { class: 'ventures' }, h('h2', {}, 'All workspaces, last 30 days'), h('div', { class: 'rows' }, h('table', {},
        h('thead', {}, h('tr', {}, ['Workspace', 'Views', 'Change', 'Clicks', 'New posts', 'Leads'].map((x) => h('th', { scope: 'col' }, x)))),
        h('tbody', {}, numbers.ventures.map((v) => h('tr', {}, h('td', {}, h('button', { type: 'button', class: 'text', onclick: () => go(v.slug, 'today') }, v.name), spark(v.days)), ...[number(v.views), v.before ? `${v.views >= v.before ? '+' : '\u2212'}${Math.abs(Math.round((v.views / v.before - 1) * 100))}%` : '', number(v.clicks), String(v.live), String(v.leads)].map((x) => h('td', {}, x)))))))) : '');
  };
  const here = slug;
  if (numbers?.slug === slug) paint(); else box.replaceChildren(h('p', { class: 'soft' }, 'Loading the numbers'));
  api(`numbers/${slug}`).then((found) => { if (here !== slug) return; const same = numbers?.slug === slug && JSON.stringify(numbers.gains) === JSON.stringify(found.gains); numbers = { ...found, slug }; if (!same) paint(); }).catch((error) => { if (!numbers) box.replaceChildren(h('p', { class: 'soft' }, error.message)); });
  return box;
}

function spark(days) {
  if (!days.some(Boolean)) return null;
  const most = Math.max(1, ...days);
  return h('div', { class: 'spark', 'aria-hidden': 'true' }, days.map((d) => { const bar = h('i'); bar.style.setProperty('--part', `${(d / most) * 100}%`); return bar; }));
}

function pipeline() {
  const open = button('Open Twenty', () => openTool('crm'), 'plain');
  if (data.deals) {
    if (!data.deals.length) return h('section', {}, h('div', { class: 'title' }, h('h2', {}, 'Deals'), open), nothing('No deals yet. People who answer with interest become a deal by themselves.'));
    const names = [...new Set(data.deals.map((d) => d.stage))], usual = ['New', 'Screening', 'Meeting', 'Proposal', 'Customer'];
    const stages = [...usual.filter((n) => names.includes(n)), ...names.filter((n) => !usual.includes(n))];
    const money = (list) => Object.entries(list.reduce((out, d) => { if (d.amount) out[d.currency] = (out[d.currency] || 0) + d.amount; return out; }, {})).map(([code, sum]) => `${number(sum)} ${code}`).join(' + ');
    return h('section', {}, h('div', { class: 'title' }, h('h2', {}, 'Deals by stage'), open), h('div', { class: 'rows' }, h('table', {}, h('thead', {}, h('tr', {}, ['Stage', 'Deals', 'Worth'].map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, stages.map((name) => { const list = data.deals.filter((d) => d.stage === name); return h('tr', {}, [name, String(list.length), money(list) || 'No amount yet'].map((x) => h('td', {}, x))); })))));
  }
  if (!data.leads.length) return null;
  const stages = Object.entries(data.leads.reduce((out, l) => { const name = (l.stage || 'new').replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase()); out[name] = (out[name] || 0) + 1; return out; }, {}));
  return h('section', {}, h('div', { class: 'title' }, h('h2', {}, 'Leads by stage'), button('All leads', () => go(slug, 'leads'), 'plain')), bars(stages));
}

function today() {
  const waiting = data.briefs.filter((b) => ['draft', 'error'].includes(b.status));
  const people = data.leads.filter((l) => l.needs_you);
  const fresh = data.findings.filter((f) => f.status === 'new').length;
  const total = waiting.length + people.length;
  const health = h('div', { class: 'notice', hidden: true });
  api('health').then((all) => {
    const broken = all.filter((x) => !x.ready);
    health.hidden = !broken.length;
    health.replaceChildren(icon('alert'), h('div', {}, h('h2', {}, 'Not ready yet'), h('ul', {}, broken.map((x) => h('li', {}, `${x.name}: ${x.fix}`)))), button('Open Connections', () => go(slug, 'connections')));
  }).catch(() => {});
  const cell = (label, n, page, tab) => h('button', { type: 'button', onclick() { if (tab) filter = tab; go(slug, page); } }, h('span', {}, label), h('b', {}, String(n)));
  const at = (status) => data.briefs.filter((b) => b.status === status).length;
  return [head('Dashboard', total ? `${total} ${total === 1 ? 'thing needs' : 'things need'} you in this workspace.` : 'Nothing needs you in this workspace.', startToday(), addIdea(true)),
    health,
    h('div', { class: 'strip' }, cell('Ideas to approve', waiting.length, 'ideas', 'waiting'), cell('Being made', at('approved'), 'ideas', 'making'), cell('People to answer', people.length, 'leads'), cell('New findings', fresh, 'research')),
    performance(), pipeline(),
    people.length ? list('People waiting for an answer', people.slice(0, 3).map(lead)) : null,
    waiting.length || !people.length ? list('Ideas to approve', waiting.slice(0, 3).map(idea), 'Ask Penny in Nod for ideas, or add one yourself.', addIdea()) : null,
    waiting.length > 3 ? h('div', {}, button(`See all ${waiting.length}`, () => { filter = 'waiting'; go(slug, 'ideas'); })) : null];
}

// ---- Forms ----

const wrap = (name, label, input, hint) => { input.id = `f-${name}`; input.name = name; return h('div', { class: 'field' }, h('label', { for: input.id }, label), input, hint ? h('small', {}, hint) : null); };
const text = (name, label, value, hint, more) => wrap(name, label, h('input', { value: value ?? '', ...more }), hint);
const area = (name, label, value, hint) => wrap(name, label, h('textarea', { value: value ?? '' }), hint);
const choose = (name, label, options, value, more) => wrap(name, label, h('select', more, options.map(([id, title]) => h('option', { value: id, selected: id === value }, title))));
const colour = (name, label, value) => wrap(name, label, h('input', { type: 'color', value }));
const lines = (value) => value.split('\n').map((s) => s.trim()).filter(Boolean);

function dialog(title, wide, ...content) {
  $('dialog').className = wide ? 'wide' : '';
  $('dialog').replaceChildren(h('header', {}, h('h2', {}, title), button(icon('close'), () => $('dialog').close(), 'plain', { 'aria-label': 'Close' })), h('div', { class: 'inside' }, content));
  $('dialog').setAttribute('aria-label', title);
  if (!$('dialog').open) $('dialog').showModal();
}

function newWorkspace() {
  app?.close();
  const form = h('form', { async onsubmit(event) {
    event.preventDefault();
    const f = form.elements;
    try {
      const made = await api('new-workspace', { name: f.name.value, audience: f.audience.value, offer: f.offer.value, tone: f.tone.value, language: f.language.value,
        look: { background: f.background.value, accent: f.accent.value, text: readable('#ffffff', f.background.value).toUpperCase() } });
      $('dialog').close();
      toast('Workspace created. Add its channels here.');
      go(made.slug, 'settings');
    } catch (error) { form.querySelector('.problem').textContent = error.message; }
  } },
  text('name', 'Name of the venture'),
  area('audience', 'Who is it for?', '', 'One or two sentences about the people you want to reach.'),
  area('offer', 'What does it offer them?'),
  text('tone', 'How should it sound?', 'Friendly, clear and practical.'),
  h('div', { class: 'pair' }, text('language', 'Language', 'English'), colour('background', 'Main colour', '#14213d'), colour('accent', 'Accent colour', '#fca311')),
  h('div', { class: 'end' }, h('span', { class: 'problem', role: 'alert' }), button('Cancel', () => $('dialog').close()), h('button', { class: 'button main' }, 'Create workspace')));
  dialog('New workspace', false, form);
}

const SOURCE = { reddit: 'Reddit', youtube: 'YouTube', hackernews: 'Hacker News', github: 'GitHub', x: 'X' };
const panel = (title, words, ...content) => h('div', { class: 'panel' }, h('div', {}, h('h2', {}, title), h('p', {}, words)), h('div', {}, content));

async function settings() {
  const { brand: b, look, music, voices, sources, platforms, usual_limit: usual, spent } = await api(`settings/${slug}`);
  const colours = { ...look, ...b.look }, sound = { music: 'calm', effects: true, ...b.sound };
  const speaks = voices[(b.language || 'English').toLowerCase()] || [];
  const channels = h('div', { class: 'field' }, h('span', { class: 'name' }, 'Channels'), h('small', {}, 'Loading from Postiz'));
  let found = null;
  const form = h('form', { async onsubmit(event) {
    event.preventDefault();
    const f = form.elements;
    const save = { name: f.name.value.trim(), audience: f.audience.value.trim(), offer: f.offer.value.trim(), tone: f.tone.value.trim(), language: f.language.value.trim(), active: f.active.checked,
      facts: lines(f.facts.value), banned_claims: lines(f.banned.value),
      look: { ...b.look, background: f.background.value.toUpperCase(), text: f.ink.value.toUpperCase(), accent: f.accent.value.toUpperCase() },
      sound: { ...b.sound, voice: f.voice.value, music: f.music.value, effects: f.effects.checked },
      ai: { writer: f.writer.value, video_design: f.video_design.value, monthly_limit: Number(f.limit.value) || 0 },
      research: { ...b.research, sources: sources.filter((s) => f[`source-${s}`].checked), searches: lines(f.searches.value) } };
    if (found) {
      save.channels = found.filter((c) => f[`channel-${c.id}`]?.checked).map((c) => ({ ...(b.channels || []).find((x) => x.postiz_channel_id === c.id), platform: c.platform, postiz_channel_id: c.id }));
    }
    try { await api(`settings/${slug}`, save); toast('Saved.'); await load(); } catch (error) { form.querySelector('.problem').textContent = error.message; }
  } },
  panel('About', 'The agents read this before they write anything.', text('name', 'Name', b.name), area('audience', 'Who is it for?', b.audience), area('offer', 'What does it offer them?', b.offer), text('tone', 'How should it sound?', b.tone), text('language', 'Language', b.language || 'English')),
  panel('What the AI may say', 'Keeps posts true, and stops claims you cannot make.',
    area('facts', 'True facts, one per line', (b.facts || []).join('\n'), 'The AI uses these and nothing else. Only add what you can prove.'),
    area('banned', 'Never say, one per line', (b.banned_claims || []).join('\n'), 'A post with one of these is stopped.')),
  panel('Where it posts', 'Each channel belongs to one workspace only.', channels),
  panel('Look and sound', 'Used in slides and videos.',
    h('div', { class: 'pair' }, colour('background', 'Main colour', colours.background), colour('ink', 'Text colour', colours.text), colour('accent', 'Accent colour', colours.accent)),
    h('div', { class: 'pair' }, choose('voice', 'Voice in videos', [...speaks.map((v) => [v, v.slice(3).replace(/^./, (c) => c.toUpperCase()) + (v[1] === 'f' ? ', woman' : ', man') + (v[0] === 'b' ? ', British' : '')]), ['none', 'No voice']], sound.voice || speaks[0] || 'none'),
      choose('music', 'Music in videos', [...new Set([...music, sound.music])].map((m) => [m, m === 'none' ? 'No music' : m.replace(/^./, (c) => c.toUpperCase())]), sound.music)),
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'effects', checked: sound.effects }), 'Soft sound when the scene changes')),
  panel('Who does the work', 'You approve the ideas and publish the drafts, whoever writes.', choose('writer', 'Who writes the posts', Object.entries(WRITERS), b.ai?.writer || 'model'),
    choose('video_design', 'How slides and videos look', [['ai', 'Designed for each idea'], ['template', 'Always the simple brand template']], b.ai?.video_design || 'ai')),
  panel('Extra: paid AI pictures and videos', 'Used only for ideas where you choose them.', text('limit', 'Most to spend each month, in US dollars', b.ai?.monthly_limit ?? usual,
    `${spent ? `${dollars(spent.cost)} used this month. ` : ''}Write 0 to switch it off. The last piece can go a little over the limit.`, { type: 'number', min: 0, max: 1000, step: '0.5' })),
  panel('Research', 'Where to look for customer problems.', area('searches', 'Usual topics, one per line, five at most', (b.research?.searches || []).join('\n')),
    h('div', { class: 'field' }, h('span', { class: 'name' }, 'Where to look'), sources.map((s) => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: `source-${s}`, checked: (b.research?.sources || ['reddit', 'hackernews']).includes(s) }), SOURCE[s] || s)))),
  panel('This workspace', 'Switching it off keeps everything in it.', h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'active', checked: b.active !== false }), 'Switched on. When it is off, nothing is made or drafted for it.')),
  h('div', { class: 'end save' }, h('span', { class: 'problem', role: 'alert' }), h('button', { class: 'button main' }, 'Save settings')));
  $('page').replaceChildren(head('Settings', 'Everything the agents know about this venture. Sales settings are in its brand file.'), form);
  const fill = async () => {
  try {
    const all = await api('channels');
    if (all.starting) {
      channels.replaceChildren(h('span', { class: 'name' }, 'Channels'), h('small', {}, `${all.starting} is waking up. Your channels appear here in about a minute.`));
      setTimeout(() => channels.isConnected && fill(), 4000);
      return;
    }
    const mine = all.filter((c) => c.group === b.postiz_group && platforms.includes(c.platform)), used = (b.channels || []).map((c) => c.postiz_channel_id);
    found = mine;
    channels.replaceChildren(h('span', { class: 'name' }, 'Channels'),
      ...mine.map((c) => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: `channel-${c.id}`, checked: used.includes(c.id) }), `${c.name} (${c.platform})${c.broken ? ', reconnect it in Postiz' : ''}`)),
      h('small', {}, mine.length ? `Only channels in the Postiz group "${b.postiz_group}" are shown, so ventures never mix.` : `Connect a channel in Postiz and put it in a group named "${b.postiz_group}". Then it appears here.`));
  } catch (error) { if (error.message) channels.replaceChildren(h('span', { class: 'name' }, 'Channels'), h('small', {}, error.message)); }
  };
  await fill();
}

// ---- Connections ----

const dollars = (value) => `$${value.toFixed(2)}`;
const HOW = { picture: 'AI pictures', video: 'AI video openings' };

/** Chooses what makes pictures or videos: an OpenRouter model, or a tool of a connected service. */
function maker(kind, all) {
  const now = all.use[kind] || {}, place = h('div', { class: 'field' }), wrong = h('p', { class: 'problem', role: 'alert' });
  const who = h('select', { 'aria-label': `What makes ${HOW[kind]}`, onchange: turn }, h('option', { value: '' }, 'Nothing yet'),
    h('option', { value: 'openrouter', selected: now.kind === 'openrouter', disabled: !all.openrouter }, all.openrouter ? 'OpenRouter' : 'OpenRouter (add its key first)'), all.mcp.map((c) => h('option', { value: c.id, selected: now.connection === c.id }, c.name)));
  let read = () => null;
  async function turn() {
    wrong.textContent = '';
    read = () => null;
    if (!who.value) return place.replaceChildren();
    place.replaceChildren(h('small', {}, 'Loading'));
    const chosen = who.value;
    try {
      if (chosen === 'openrouter') {
        const list = await api(`models/${kind}`);
        const model = h('select', {}, h('option', { value: '' }, 'Choose a model'), list.map((m) => h('option', { value: m.id, selected: m.id === now.model }, m.name)));
        read = () => ({ kind: 'openrouter', model: model.value });
        if (who.value === chosen) place.replaceChildren(wrap(`${kind}-model`, 'Model', model, 'Prices differ a lot. Check the model on openrouter.ai first.'));
      } else {
        const list = await api(`tools/${chosen}`);
        const mine = now.connection === chosen ? now : {};
        const send = h('textarea', { class: 'code', spellcheck: 'false' });
        const tool = h('select', { onchange: () => { send.value = JSON.stringify(list.find((t) => t.name === tool.value)?.arguments || {}, null, 2); about.textContent = list.find((t) => t.name === tool.value)?.about || ''; } },
          h('option', { value: '' }, 'Choose a tool'), list.map((t) => h('option', { value: t.name, selected: t.name === mine.tool }, t.name)));
        const about = h('small', {}, list.find((t) => t.name === mine.tool)?.about || '');
        send.value = mine.arguments ? JSON.stringify(mine.arguments, null, 2) : '';
        read = () => { let given; try { given = JSON.parse(send.value); } catch { throw new Error('What to send is not correct JSON yet.'); } return { kind: 'mcp', connection: chosen, tool: tool.value, arguments: given }; };
        if (who.value === chosen) place.replaceChildren(wrap(`${kind}-tool`, 'Tool', tool), about, wrap(`${kind}-send`, 'What to send', send, 'The app fills in {prompt}, {ratio} and {seconds}. Add anything else the service needs, such as the name of its model.'));
      }
    } catch (error) { place.replaceChildren(h('small', { class: 'problem' }, error.message)); }
  }
  turn();
  const act = [button('Save', async () => { try { await api(`use/${kind}`, { use: read() }); toast('Saved.'); await load(); } catch (error) { wrong.textContent = error.message; } }, true)];
  if (kind === 'picture' && now.kind) act.push(button('Make a test picture', () => tryPicture()));
  return [who, place, wrong, h('div', { class: 'does' }, act)];
}

function tryPicture() {
  const shown = h('div', { class: 'reel' }), wrong = h('span', { class: 'problem', role: 'alert' });
  const form = h('form', { async onsubmit(event) {
    event.preventDefault();
    const go = form.querySelector('.main');
    go.disabled = true; go.textContent = 'Making it'; wrong.textContent = '';
    try {
      const made = await api('try', { prompt: form.elements.prompt.value });
      shown.replaceChildren(h('img', { src: made.picture, alt: 'Test picture' }));
      toast(made.cost === null ? 'Done. This service does not tell its price.' : `Done. It cost ${made.cost < .01 ? 'less than $0.01' : dollars(made.cost)}.`);
    } catch (error) { wrong.textContent = error.message; }
    go.disabled = false; go.textContent = 'Make one picture';
  } }, area('prompt', 'What should it show?', 'A small clothing shop at night with one warm lamp on, seen from the street, calm mood.', 'This makes one real picture and costs what one picture costs.'), shown,
  h('div', { class: 'end' }, wrong, h('button', { class: 'button main' }, 'Make one picture')));
  dialog('Test picture', false, form);
}

function addConnection() {
  const form = h('form', { async onsubmit(event) {
    event.preventDefault();
    const f = form.elements, go = form.querySelector('.main');
    go.disabled = true;
    try { await api('connect', { name: f.name.value, url: f.url.value, auth: f.auth.value, key: f.key.value }); $('dialog').close(); toast('Connected. Now choose what it makes.'); await load(); } catch (error) { form.querySelector('.problem').textContent = error.message; }
    go.disabled = false;
  } },
  h('div', { class: 'does' }, h('button', { type: 'button', class: 'button', onclick() { Object.assign(form.elements.name, { value: 'fal' }); form.elements.url.value = 'https://mcp.fal.ai/mcp'; form.elements.auth.value = 'bearer'; form.elements.key.focus(); } }, 'Fill in fal')),
  text('name', 'Name', ''), text('url', 'Address of its MCP server', '', 'It usually ends with /mcp. One on your own computer works too, such as http://localhost:3000/mcp.', { type: 'url', placeholder: 'https://' }),
  choose('auth', 'How it signs in', [['bearer', 'Key (the usual way)'], ['x-api-key', 'Key in X-API-Key'], ['none', 'No key']], 'bearer'), text('key', 'Key', '', 'Saved only on this computer. Services with a browser sign-in only, such as Higgsfield, connect in Nod instead.', { type: 'password', autocomplete: 'off' }),
  h('div', { class: 'end' }, h('span', { class: 'problem', role: 'alert' }), button('Cancel', () => $('dialog').close()), h('button', { class: 'button main' }, 'Connect')));
  dialog('Add an MCP connection', false, form);
}

const APPS = { claude: ['Claude Code', /claude/i], codex: ['Codex', /codex/i] };
const since = (seconds) => (seconds < 90 ? 'just now' : seconds < 5400 ? `${Math.round(seconds / 60)} minutes ago` : seconds < 129600 ? `${Math.round(seconds / 3600)} hours ago` : `${Math.round(seconds / 86400)} days ago`);
const lamp = (good, words) => h('span', { class: `state ${good ? 'drafted' : 'off-line'}` }, words);

/** The AI apps that have been here through MCP. Claude Code and Codex are always listed, so you can connect them. */
function appsSeen(all) {
  const known = Object.entries(APPS).map(([id, [name, test]]) => ({ id, name, seen: all.apps.filter((a) => test.test(a.name)).sort((a, b) => a.ago - b.ago)[0] }));
  const others = all.apps.filter((a) => !Object.values(APPS).some(([, test]) => test.test(a.name))).map((a) => ({ name: a.name, seen: a }));
  return [...known, ...others];
}

async function connectApp(id, name) {
  const { command } = await api('connect-app', { app: id });
  const wait = h('p', { class: 'state' }, 'Waiting for the first connection');
  dialog(`Connect ${name}`, false, h('div', { class: 'steps' },
    h('p', {}, id === 'other' ? 'Add an MCP server with this address and header in your app.' : 'Paste this in the Terminal once. Then open the app.'),
    h('pre', {}, command), h('p', { class: 'soft' }, 'This contains a private key. It lets the app suggest ideas and make drafts. It cannot approve or publish.'), wait),
  h('div', { class: 'end' }, button('Close', () => $('dialog').close()), button('Copy', async () => { await navigator.clipboard.writeText(command); toast('Copied.'); }, true)));
  const before = Date.now();
  const look = async () => {
    if (!wait.isConnected || !$('dialog').open) return;
    const now = await api('connections').catch(() => null);
    const found = now && appsSeen(now).find((a) => (id === 'other' ? !APPS[a.id] : a.id === id) && a.seen && a.seen.ago * 1000 < Date.now() - before + 3000);
    if (found) { wait.className = 'state drafted'; wait.textContent = `${found.name} is connected`; await connections(); return; }
    setTimeout(look, 3000);
  };
  look();
}

function modelForm(all) {
  const names = { openrouter: 'OpenRouter (hundreds of models, one key)', deepseek: 'DeepSeek, directly', ollama: 'Free, on this computer (Ollama)', other: 'Another service' };
  const now = Object.entries(all.services).find(([, base]) => base === all.base)?.[0] || (all.base ? 'other' : 'openrouter');
  const wrong = h('span', { class: 'problem', role: 'alert' }), price = h('small', {}, '');
  let list = [];
  const service = choose('service', 'Service', Object.entries(names), now, { onchange: turn });
  const address = text('base', 'Address of the service', all.base, 'It usually ends with /v1.', { type: 'url' });
  const key = text('key', 'Key', '', ' ', { type: 'password', autocomplete: 'off' });
  const options = h('datalist', { id: 'models' });
  const model = text('model', 'Model', all.words, null, { list: 'models', autocomplete: 'off', placeholder: 'Type to search, for example deepseek', oninput: cost });
  model.append(price, options);
  const get = (field) => field.querySelector('input, select');
  const base = () => (get(service).value === 'other' ? get(address).value : all.services[get(service).value]);
  function cost() { const found = list.find((m) => m.id === get(model).value.trim()); price.textContent = found?.price ? (found.price === 'Free' ? 'Free' : `${found.price} per million tokens`) : list.length ? `${list.length} models to choose from` : ''; }
  async function fill() {
    list = [];
    try { list = await api('list-models', { base: base(), key: get(key).value }); } catch { /* the person can still type a name */ }
    options.replaceChildren(...list.map((m) => h('option', { value: m.id }, [m.name, m.price].filter(Boolean).join(', '))));
    cost();
  }
  function turn() {
    const chosen = get(service).value;
    address.hidden = chosen !== 'other'; key.hidden = chosen === 'ollama';
    key.querySelector('small').textContent = chosen === now && all.has.model ? 'A key is saved. Leave this empty to keep it.' : { openrouter: 'Make one on openrouter.ai, under Keys.', deepseek: 'Make one on platform.deepseek.com, under API keys.' }[chosen] || '';
    get(model).value = chosen === now ? all.words : '';
    fill();
  }
  get(key).addEventListener('change', fill);
  turn();
  return h('form', { async onsubmit(event) {
    event.preventDefault();
    const go = event.currentTarget.querySelector('.main');
    go.disabled = true; go.textContent = 'Testing'; wrong.textContent = '';
    try { await api('model', { base: base(), key: get(key).value, model: get(model).value }); toast('It works, and it is saved.'); await connections(); } catch (error) { wrong.textContent = error.message; }
    go.disabled = false; go.textContent = 'Test and save';
  } }, service, address, key, model, h('div', { class: 'end' }, wrong, h('button', { class: 'button main' }, 'Test and save')));
}

function keyForm(label, hint, path, saved, done, link) {
  const input = h('input', { type: 'password', autocomplete: 'off', 'aria-label': label, placeholder: saved ? 'Saved. Paste a new key to change it.' : 'Paste the key' });
  const wrong = h('p', { class: 'problem', role: 'alert' });
  return h('form', { class: 'one', async onsubmit(event) {
    event.preventDefault(); wrong.textContent = '';
    try { toast(done(await api(path, { key: input.value }))); await connections(); } catch (error) { wrong.textContent = error.message; }
  } }, h('div', { class: 'search near' }, input, h('button', { class: 'button' }, 'Save')), h('small', { class: 'soft' }, hint, link ? [' ', link] : null), wrong);
}

/** Shows the form when something is not connected yet. After that, only its state and a button to change it. */
function folded(good, words, form) {
  if (!good) return [lamp(false, 'Not connected'), form()];
  const place = h('div', {}), open = h('div', { class: 'title flat' }, lamp(true, words), button('Change', () => { place.replaceChildren(form()); open.lastChild.remove(); }));
  return [open, place];
}

const MODE = { auto: 'Only when needed', on: 'Always on', off: 'Off' };
const STATE = { awake: ['Running', 'drafted'], asleep: ['Asleep', 'off-line'], starting: ['Starting', 'approved'], off: ['Off', 'off-line'], error: ['Did not start', 'error'], away: ['Not running', 'error'] };
const clock = (seconds) => new Date(seconds * 1000).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/** The apps of the platform: what each one does now, and when it may run. */
async function showParts(place, given) {
  const now = given || await api('parts').catch((error) => { place.replaceChildren(h('p', { class: 'problem' }, error.message)); });
  if (!now || !place.isConnected && given) return;
  place.replaceChildren(...[
    now.keeper ? null : h('p', { class: 'notice slim' }, 'Nothing sleeps yet. Start the platform with the Mac app, or keep "python3 ge.py power" running in the Terminal.'),
    h('div', { class: 'rows' }, now.parts.map((p) => {
      const pick = h('select', { 'aria-label': `When ${p.name} runs`, async onchange() { try { await showParts(place, await api(`part/${p.id}`, { mode: pick.value })); if (p.id === 'crm') await load(); } catch (error) { toast(error.message); } } },
        Object.entries(MODE).map(([id, label]) => h('option', { value: id, selected: id === p.mode }, label)));
      return h('div', { class: 'row' }, h('div', {}, h('h3', {}, p.name), h('p', {}, p.does),
        h('div', { class: 'facts' }, h('span', { class: `state ${STATE[p.state][1]}` }, STATE[p.state][0]), p.error || p.why ? h('span', { class: p.error ? 'bad' : '' }, p.error || p.why) : null, p.next && p.state === 'asleep' ? h('span', {}, `Wakes up before your post of ${clock(p.next)}`) : null)), pick);
    }))].filter(Boolean));
  setTimeout(() => { if (place.isConnected && !place.contains(document.activeElement)) showParts(place); else if (place.isConnected) setTimeout(() => place.isConnected && showParts(place), 5000); }, 5000);
}

function customersIn(all) {
  if (!all.crm.on) return h('p', { class: 'soft' }, 'Twenty is off. Your leads are in the simple list. To use it, set Twenty to "Only when needed" above. The first start downloads it.');
  return [h('p', { class: 'soft' }, 'Open Customers in the side panel, make one workspace for each venture, then make a key in Twenty: Settings, APIs and Webhooks, Create key.'),
    h('div', { class: 'rows' }, all.writers.map((w) => {
      const linked = all.crm.linked.includes(w.slug), key = h('input', { type: 'password', autocomplete: 'off', 'aria-label': `Twenty key of ${w.name}`, placeholder: 'Paste the key of its workspace' });
      return h('div', { class: 'row' }, h('div', {}, h('h3', {}, w.name), linked ? lamp(true, 'Connected') : key),
        linked ? button('Disconnect', async () => { await api(`crm-off/${w.slug}`, {}); toast('Disconnected. Nothing was removed from Twenty.'); await connections(); }, 'plain') : button('Connect', async () => { await api(`crm-key/${w.slug}`, { key: key.value }); toast('Connected. Your leads appear in Twenty soon.'); await connections(); }));
    }))];
}

/** Who writes: the AI model, or an AI app that is really connected. */
function writerChoice(all, w) {
  const linked = appsSeen(all).filter((a) => a.seen && APPS[a.id]);
  const pick = h('select', { 'aria-label': `Who writes for ${w.name}`, async onchange() {
    try { await api(`writer/${w.slug}`, { writer: pick.value }); toast('Saved.'); } catch (error) { toast(error.message); }
  } }, h('option', { value: 'model', selected: w.writer === 'model' }, all.model_ready ? `${all.words.split('/').at(-1)}, by itself` : 'AI model (no key yet)'),
  h('option', { value: 'app', selected: w.writer === 'app', disabled: !linked.length && w.writer !== 'app' }, linked.length ? `${linked.map((a) => a.name).join(' or ')}, when I ask` : 'Claude Code or Codex (connect it first)'));
  return h('div', { class: 'row' }, h('h3', {}, w.name), pick);
}

async function connections() {
  const all = await api('connections');
  if (view !== 'connections') return;
  const used = all.spending.filter((x) => x.pieces), extra = Object.keys(all.use).length || all.mcp.length;
  const key = h('input', { type: 'password', autocomplete: 'off', 'aria-label': 'OpenRouter key', placeholder: all.openrouter ? 'A key is saved. Paste a new one to change it.' : 'Paste your OpenRouter key' });
  const parts = h('div', {}, h('p', { class: 'soft' }, 'Looking'));
  showParts(parts);
  $('page').replaceChildren(head('Connections', 'Everything the platform uses, for all your workspaces. Keys are saved only on this computer.'),
    h('div', { class: 'panels' },
      panel('AI model', 'Writes posts and designs slides and videos by itself, day and night.', folded(all.model_ready, `Connected to ${all.words}`, () => modelForm(all))),
      panel('AI apps', 'Claude Code and Codex work through MCP with your own plan, so they need no AI key. They work when you ask them.', h('div', { class: 'rows' }, appsSeen(all).map((a) => h('div', { class: 'row' },
        h('div', {}, h('h3', {}, a.name), lamp(a.seen, a.seen ? `Connected, last used ${since(a.seen.ago)}` : 'Not connected')), a.id ? button(a.seen ? 'Connect again' : 'Connect', () => connectApp(a.id, a.name), !a.seen && !all.model_ready) : null))),
      h('div', { class: 'does' }, button([icon('plus'), 'Another MCP app'], () => connectApp('other', 'another app')))),
      panel('Who writes for each workspace', 'Everything becomes a draft, whoever writes it.', h('div', { class: 'rows' }, all.writers.map((w) => writerChoice(all, w)))),
      panel('Posting', 'Postiz puts the drafts on your calendar.', folded(all.has.postiz, 'Connected', () => keyForm('Postiz key', 'In Postiz: Settings, Developers, Public API.', 'postiz-key', all.has.postiz, (r) => `Connected. ${r.channels} ${r.channels === 1 ? 'channel' : 'channels'} found.`, h('button', { type: 'button', class: 'text', onclick: () => openTool('posts') }, 'Open Postiz')))),
      panel('Search on X', 'Optional. Reddit, YouTube, Hacker News and GitHub work without a key.', folded(all.has.x, 'Connected', () => keyForm('X API token', 'The bearer token of the official X API.', 'x-key', all.has.x, () => 'Saved.'))),
      panel('Apps on this computer', 'They sleep until something needs them, and then start by themselves. Only the small hub always runs. Activity shows what it did and why.', parts),
      panel('Customers in Twenty', 'A full customer database with companies and deals. Each venture has its own workspace.', customersIn(all)),
      h('details', { class: 'panel extra', open: Boolean(extra) }, h('summary', {}, h('h2', {}, 'Extra: paid AI pictures and videos'), h('p', {}, 'For realistic pictures and film. Switched off until you give a workspace a monthly limit in its settings.')),
        h('div', { class: 'fields' }, h('h3', {}, 'OpenRouter key'), h('div', { class: 'search near' }, key, button('Save key', async () => { await api('openrouter-key', { key: key.value }); toast('Saved.'); await load(); })),
          h('h3', {}, HOW.picture), maker('picture', all), h('h3', {}, HOW.video), maker('video', all),
          h('h3', {}, 'Other picture and video services'), all.mcp.length ? h('div', { class: 'rows' }, all.mcp.map((c) => h('div', { class: 'row' }, h('div', {}, h('h3', {}, c.name), h('p', {}, c.url)),
            button('Remove', async () => { await api('disconnect', { id: c.id }); toast('Removed.'); await load(); }, 'plain')))) : null,
          h('div', { class: 'does' }, button([icon('plus'), 'Add an MCP connection'], addConnection)),
          used.length ? [h('h3', {}, 'Spent this month'), h('div', { class: 'rows' }, used.map((x) => h('div', { class: 'row' }, h('div', {}, h('h3', {}, x.name), h('p', {}, `${x.pieces} made${x.unpriced ? `, ${x.unpriced} without a known price` : ''}`)), h('b', {}, dollars(x.cost)))))] : null))));
}

// ---- Activity: what the platform decided, and why ----

let kinds = 'all';
const KINDS = { all: 'Everything', decision: 'Your choices', content: 'Made', power: 'Sleep and wake' };
const inKind = (e) => kinds === 'all' || e.kind === kinds || (kinds === 'content' && ['idea', 'draft', 'research'].includes(e.kind));

const clockTime = (seconds) => new Date(seconds * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
const long = (seconds) => { const m = Math.round(seconds / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`; };

const startToday = () => button('Start today', async () => { toast((await api('day', { go: true })).message); if (view === 'activity') await activity(); });

/** The round of today, and on a rented server also how long it stays on. */
function todaySection(day) {
  const m = day.machine, times = [['', 'Only when I press Start'], ...Array.from({ length: 34 }, (_, n) => `${String(5 + Math.floor(n / 2)).padStart(2, '0')}:${n % 2 ? '30' : '00'}`).map((t) => [t, `Every day at ${t}`])];
  const pick = h('select', { 'aria-label': 'When today starts by itself', async onchange(event) { try { toast((await api('day', { at: event.target.value })).message); } catch (error) { toast(error.message); } } },
    times.map(([id, label]) => h('option', { value: id, selected: id === day.at }, label)));
  const wake = m?.wake_at ? ` It wakes up again ${new Date(m.wake_at * 1000).toLocaleDateString('en-GB', { weekday: 'long' })} at ${clockTime(m.wake_at)}${m.wake_for === 'post' ? ' for a post' : ''}.` : '';
  const act = (what) => async () => { toast((await api('machine', { do: what })).message); await activity(); };
  return h('section', {}, h('h2', {}, 'Today'), h('div', { class: 'rows' },
    h('div', { class: 'row' }, h('div', {}, h('h3', {}, day.running || (day.done ? 'Today is done' : 'Not started yet')),
      h('p', {}, day.done && !day.running ? day.said.join(' ') : 'It looks for new findings and suggests ideas for every workspace. Nothing is made before you approve it.')),
    h('div', { class: 'does' }, day.done || day.running ? null : startToday(), pick)),
    m ? h('div', { class: 'row' }, h('div', {}, h('h3', {}, m.off ? 'This server is switching off' : 'This server is on'),
      h('p', {}, `${m.off || !m.why ? '' : `${m.why}. `}${m.until && !m.off ? `If you do nothing, it can switch off from ${clockTime(m.until)}. ` : ''}It was on for ${long(m.used)} of ${long(m.limit)} today.${wake}`)),
    h('div', { class: 'does' }, button('Stay on 1 hour', act('stay')), button('Switch off', act('off'), 'plain'))) : null));
}

async function activity() {
  const [events, now, round] = await Promise.all([api('activity'), api('parts'), api('day')]);
  if (view !== 'activity') return;
  const awake = now.parts.filter((p) => ['awake', 'starting'].includes(p.state)), day = (when) => new Date(when).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
  const shown = events.filter(inKind).slice(0, 150), days = [...new Set(shown.map((e) => day(e.when)))];
  $('page').replaceChildren(head('Activity', 'What happened in all your workspaces, and why something runs or sleeps.'), todaySection(round),
    h('section', {}, h('h2', {}, 'Now'), h('div', { class: 'rows' },
      now.parts.filter((p) => p.mode !== 'off').map((p) => h('div', { class: 'row' }, h('div', {}, h('h3', {}, p.name), p.why || p.error ? h('p', {}, p.error || p.why) : null), h('span', { class: `state ${STATE[p.state][1]}` }, STATE[p.state][0])))),
      h('p', { class: 'soft gap' }, now.free === null || now.free === undefined ? server ? 'The helper on the server is not running, so nothing can sleep.' : 'The helper on your computer is not running, so nothing can sleep. Start the platform with the Mac app.'
        : `${now.free}% of your memory is free. ${now.tight ? 'That is low, so only one heavy part runs at a time and it sleeps sooner.' : awake.length ? 'That is enough to work normally.' : 'Everything heavy is asleep.'}`)),
    h('div', { class: 'tabs' }, Object.entries(KINDS).map(([id, label]) => h('button', { type: 'button', 'aria-pressed': String(kinds === id), onclick() { kinds = id; activity(); } }, label))),
    ...(days.length ? days.map((d) => h('section', {}, h('h2', {}, d), h('div', { class: 'rows log' }, shown.filter((e) => day(e.when) === d).map((e) => h('div', { class: 'row' },
      h('time', {}, new Date(e.when).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })), h('p', {}, e.kind === 'power' ? e.text : [h('b', {}, e.who), ` ${e.text}`], e.brand ? h('span', { class: 'soft' }, e.brand) : null))))))
      : [nothing('Nothing happened yet. Approve an idea and watch it here.')]));
  timer = setTimeout(() => view === 'activity' && !document.querySelector('dialog[open], select:focus') && activity().catch(() => {}), 10000);
}

// ---- Data: every table as it is, and a CSV file of it ----

let table = 'briefs';
const TABLE = { brands: 'Workspaces', channels: 'Channels', evidence: 'Findings', briefs: 'Ideas', content: 'Captions', results: 'Results', leads: 'Leads', skills: 'Skills', spending: 'Spending', events: 'Activity' };

async function tables() {
  const all = await api(`data/${table}`);
  if (view !== 'tables') return;
  const save = () => {
    // A cell that starts like a formula gets a quote in front, so a spreadsheet never runs it.
    const cell = (v) => `"${String(v).replace(/^([=+\-@\t\r])/, "'$1").replaceAll('"', '""')}"`;
    const file = URL.createObjectURL(new Blob(['\ufeff', [['Number', ...all.fields], ...all.rows].map((r) => r.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }));
    h('a', { href: file, download: `growth-engine-${table}.csv` }).click();
    setTimeout(() => URL.revokeObjectURL(file), 10000);
  };
  const at = all.fields.indexOf('Status') + 1;
  const judge = (row, choice, done) => button(done, async () => { await api('skill', { id: row[0], choice }); toast('Saved.'); await tables(); }, choice === 'accepted' ? '' : 'plain');
  $('page').replaceChildren(head('Data', 'Everything the platform knows, in one small file on this computer. A copy is kept for each of the last 14 days.', button('Download as CSV', save)),
    h('div', { class: 'tabs' }, all.tables.map((id) => h('button', { type: 'button', 'aria-pressed': String(table === id), onclick() { table = id; tables().catch((error) => toast(error.message)); } }, TABLE[id] || id))),
    all.rows.length ? h('div', { class: 'rows sheet', tabindex: 0, role: 'region', 'aria-label': TABLE[table] }, h('table', {}, h('thead', {}, h('tr', {}, table === 'skills' ? h('th', {}, 'Your choice') : null, all.fields.map((f) => h('th', { scope: 'col' }, f)))),
      h('tbody', {}, [...all.rows].reverse().slice(0, 300).map((row) => h('tr', {}, table === 'skills' ? h('td', {}, row[at] === 'accepted' ? judge(row, 'rejected', 'Reject') : [judge(row, 'accepted', 'Accept'), judge(row, 'rejected', 'Reject')]) : null, row.slice(1).map((v) => h('td', { title: String(v).slice(0, 1000) }, String(v).slice(0, 160)))))))) : nothing('This table is still empty.'));
}

function signIn() {
  document.body.className = 'alone';
  const key = h('input', { type: 'password', autocomplete: 'current-password', id: 'key' }), wrong = h('p', { class: 'problem', role: 'alert' });
  $('page').replaceChildren(h('form', { class: 'sign', async onsubmit(event) {
    event.preventDefault();
    try { await api('sign-in', { key: key.value }); show(); } catch (error) { wrong.textContent = error.message; }
  } }, h('h1', {}, 'Growth Engine'), h('div', { class: 'field' }, h('label', { for: 'key' }, 'Your key'), key, h('small', {}, 'It is the DASHBOARD_KEY line in the .env file. The Mac app signs you in by itself.')), wrong, h('button', { class: 'button main' }, 'Sign in')));
  key.focus();
}

window.addEventListener('hashchange', show);
app?.onReload?.(show);
show();
