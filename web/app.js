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

async function api(path, body) {
  const answer = await fetch(`/api/${path}`, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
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

const button = (label, action, main, more) => h('button', { type: 'button', class: main ? 'button main' : 'button', ...more, async onclick(event) {
  const self = event.currentTarget;
  self.disabled = true;
  try { await action(); } catch (error) { if (error.message) toast(error.message); } finally { self.disabled = false; }
} }, label);

// ---- Colours: each workspace wears its own brand ----

const light = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4));
  return .2126 * r + .7152 * g + .0722 * b;
};
const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
const readable = (wanted, on) => (contrast(wanted, on) >= 4.5 ? wanted : contrast('#ffffff', on) > contrast('#101418', on) ? '#ffffff' : '#101418');
function wear(look) {
  const style = document.documentElement.style;
  const set = { '--ground': look.background, '--on-ground': readable(look.text, look.background), '--accent': look.accent, '--on-accent': readable(look.background, look.accent) };
  for (const [name, value] of Object.entries(set)) style.setProperty(name, value);
}

// ---- Side panel ----

const VIEWS = [['today', 'Today'], ['ideas', 'Ideas'], ['research', 'Research'], ['leads', 'Leads'], ['results', 'Results'], ['settings', 'Settings']];
const TOOLS = [['chat', 'Chat with Nod'], ['posts', 'Posts and calendar'], ['sales', 'Sales emails'], ['slides', 'Slide editor'], ['steps', 'Workflows'], ['data', 'All data']];

function rail(open) {
  const space = spaces.find((s) => s.slug === slug);
  const link = (label, count, current, action) => h('li', {}, h('button', { type: 'button', class: 'link', 'aria-current': current ? 'page' : null, onclick: action },
    label, count ? h('span', { class: 'count', 'aria-label': `${count} waiting` }, String(count)) : null));
  $('rail').replaceChildren(
    app ? h('div', { class: 'drag' }) : '',
    h('div', {}, h('select', { class: 'switch', 'aria-label': 'Workspace', onchange(event) {
      if (event.target.value === '+') { event.target.value = slug; newWorkspace(); } else go(event.target.value, view);
    } }, spaces.map((s) => h('option', { value: s.slug, selected: s.slug === slug }, s.name + (s.active ? '' : ' (off)') + (s.waiting && s.slug !== slug ? ` (${s.waiting})` : ''))),
    h('option', { value: '+' }, 'New workspace'))),
    h('ul', {}, VIEWS.map(([id, label]) => link(label, id === 'today' ? space?.waiting : id === 'research' ? space?.new_findings : 0, !open && id === view, () => go(slug, id)))),
    h('div', {}, h('div', { class: 'group' }, 'Tools'), h('ul', {}, TOOLS.map(([id, label]) => link(label, 0, open === id, () => openTool(id))))),
  );
}

function openTool(id) {
  const address = id === 'chat' ? 'http://localhost:4310' : id === 'sales' ? (ports[slug] ? `http://localhost:${ports[slug]}` : '') : tools[id];
  if (id === 'sales' && !address) return toast('Sales emails are not set up for this workspace yet. See docs/outreach.md.');
  if (app) { app.open(id, slug); rail(id); } else window.open(address, '_blank', 'noopener');
}

function go(space, page) {
  app?.close();
  const next = `#/${space}/${page}`;
  if (location.hash === next) load(); else location.hash = next;
}

// ---- Loading ----

async function load() {
  clearTimeout(timer);
  const all = await api('workspaces');
  spaces = all.workspaces; tools = all.tools; ports = all.sales;
  const [, wanted, page] = location.hash.split('/');
  const next = spaces.find((s) => s.slug === wanted) || spaces.find((s) => s.active) || spaces[0];
  if (next.slug !== slug) data = null;
  slug = next.slug;
  view = VIEWS.some(([id]) => id === page) ? page : 'today';
  document.body.className = app ? 'mac' : '';
  document.title = `${next.name}: Growth Engine`;
  wear(next.look);
  rail();
  if (view === 'settings') return settings();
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
const list = (title, rows, empty) => h('section', {}, title ? h('h2', {}, title) : null, rows.length ? rows : h('p', { class: 'empty' }, empty));

function draw() {
  $('page').replaceChildren(...{ today, ideas, research, leads, results }[view]().flat(3).filter(Boolean));
}

// ---- Ideas ----

const FORMAT = { text: 'Text post', image: 'Picture', carousel: 'Carousel', video: 'Video', clips: 'Clips from a long video' };
const STATUS = { draft: 'Waiting for you', approved: 'Being made', drafted: 'In Postiz', error: 'Needs a fix', rejected: 'Rejected' };

const media = (file, controls) => (file.video ? h('video', { src: file.path + (controls ? '' : '#t=2'), controls, preload: 'metadata', muted: !controls, playsinline: true })
  : h('img', { src: file.path, alt: 'Slide', loading: 'lazy' }));

async function decide(brief, choice, done) {
  await api(`decide-brief/${slug}`, { id: brief.id, choice });
  $('dialog').close();
  toast(done);
  await load();
}

function ideaButtons(b) {
  const out = [];
  if (['draft', 'error', 'rejected'].includes(b.status)) out.push(button('Approve', () => decide(b, 'approve', 'Approved. It is being made now.'), b.status !== 'rejected'));
  if (['draft', 'error'].includes(b.status)) out.push(button('Edit', () => editIdea(b)));
  if (['draft', 'error', 'approved'].includes(b.status)) out.push(button('Reject', () => decide(b, 'reject', 'Rejected.')));
  if (b.status === 'rejected') out.push(button('Bring back', () => decide(b, 'restore', 'Back in your list.')));
  return out;
}

function idea(b) {
  const first = b.files[0];
  const state = b.status === 'approved' ? (b.format !== 'text' && b.making ? 'Making the files' : 'Writing the captions') : STATUS[b.status];
  return h('article', { class: first ? 'row pictured' : 'row' },
    first ? h('button', { type: 'button', class: 'preview', 'aria-label': `Look at ${b.title}`, onclick: () => look(b) }, media(first), b.files.length > 1 ? h('span', {}, `${b.files.length} slides`) : null) : null,
    h('div', {}, h('h3', {}, b.title), h('div', { class: 'meta' }, `${FORMAT[b.format]}. ${state}.`), h('p', {}, b.angle || b.source_video), b.note ? h('p', { class: b.status === 'error' ? 'bad' : 'say' }, b.note) : null),
    h('div', { class: 'does' }, ideaButtons(b), b.captions.length || b.files.length ? button('Look', () => look(b)) : null));
}

function look(b) {
  const clip = b.files.some((f) => f.path.includes('/clip-'));
  dialog(b.title, true,
    b.files.length ? h('div', { class: 'reel' }, b.files.map((f) => media(f, true))) : null,
    b.captions.map((c) => h('div', { class: 'row' }, h('div', {}, h('h3', {}, c.channel), h('p', { class: 'say' }, c.text || 'Not written yet.')))),
    h('div', { class: 'end' }, b.status === 'drafted' ? button('Open in Postiz', () => { $('dialog').close(); openTool('posts'); }, true) : ideaButtons(b),
      b.files.length && !clip && ['draft', 'error'].includes(b.status) ? button('Make it again', () => decide(b, 'remake', 'It will be made again.')) : null, button('Close', () => $('dialog').close())));
}

function editIdea(b = { format: 'carousel' }) {
  const field = (name) => form.elements[name];
  const form = h('form', { method: 'dialog', async onsubmit(event) {
    event.preventDefault();
    try {
      await api(`brief/${slug}`, { id: b.id, title: field('title').value, format: field('format').value, angle: field('angle').value, offer: field('offer').value,
        source_video: field('source_video').value, may_use: field('may_use').checked });
      $('dialog').close();
      toast('Saved. Approve it when you are ready.');
      await load();
    } catch (error) { form.querySelector('.problem').textContent = error.message; }
  } },
  text('title', 'Title', b.title),
  choose('format', 'What to make', Object.entries(FORMAT), b.format, { onchange: turn }),
  h('div', { id: 'long', class: 'field' }, h('label', { for: 'f-source_video' }, 'Link of the long video'), h('input', { id: 'f-source_video', name: 'source_video', type: 'url', value: b.source_video || '' }),
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'may_use', checked: b.may_use }), 'This video is mine, or I have permission to use it')),
  area('angle', 'What should it tell people?', b.angle, 'Start with their problem, then the useful part.'),
  text('offer', 'What should they do next?', b.offer, 'Leave this empty to use the usual offer.'),
  h('div', { class: 'end' }, h('span', { class: 'problem', role: 'alert' }), button('Cancel', () => $('dialog').close()), h('button', { class: 'button main' }, 'Save')));
  function turn() { form.querySelector('#long').hidden = field('format').value !== 'clips'; }
  dialog(b.id ? 'Edit idea' : 'New idea', false, form);
  turn();
}

function ideas() {
  const groups = { waiting: ['draft', 'error'], making: ['approved'], ready: ['drafted'], rejected: ['rejected'] };
  const names = { waiting: 'Waiting for you', making: 'Being made', ready: 'In Postiz', rejected: 'Rejected' };
  const found = data.briefs.filter((b) => groups[filter].includes(b.status));
  const empty = { waiting: 'Nothing is waiting. Add an idea, or ask Penny in Nod for some.', making: 'Nothing is being made right now.', ready: 'Approved ideas appear here when their drafts are in Postiz.', rejected: 'You have not rejected anything.' };
  return [head('Ideas', 'Approve an idea and the platform makes it. It then waits in Postiz until you schedule it.', button('New idea', () => editIdea(), true)),
    h('div', { class: 'tabs' }, Object.entries(names).map(([id, label]) => h('button', { type: 'button', class: 'button', 'aria-pressed': String(filter === id), onclick() { filter = id; draw(); } },
      `${label} (${data.briefs.filter((b) => groups[id].includes(b.status)).length})`))),
    list('', found.map(idea), empty[filter])];
}

// ---- Research ----

const web = (address) => /^https?:\/\//.test(address);
function finding(f) {
  const choose = (choice, done) => async () => { await api(`decide-finding/${slug}`, { id: f.id, choice }); toast(done); await load(); };
  return h('article', { class: 'row' },
    h('div', {}, h('h3', {}, f.title), h('div', { class: 'meta' }, [f.platform, f.seen_on, f.engagement].filter(Boolean).join(', ')), f.summary ? h('p', {}, f.summary) : null,
      web(f.source) ? h('a', { href: f.source, target: '_blank', rel: 'noopener noreferrer' }, 'Open the source') : null),
    h('div', { class: 'does' }, f.status === 'new' ? [button('Keep', choose('accepted', 'Kept.'), true), button('Drop', choose('rejected', 'Dropped.'))]
      : [button('Use for an idea', () => editIdea({ title: f.title.slice(0, 120), format: 'carousel', angle: f.summary }), true), button('Drop', choose('rejected', 'Dropped.'))]));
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
    h('div', {}, h('h3', {}, l.company ? `${l.name}, ${l.company}` : l.name), h('div', { class: 'meta' }, [l.stage, l.intent.replaceAll('_', ' '), l.meeting && `meeting ${l.meeting.replace('T', ' ').slice(0, 16)}`].filter(Boolean).join(', ')),
      l.reply ? h('p', { class: 'say' }, l.reply) : null),
    h('div', { class: 'does' }, l.needs_you ? [button('Answer in Sellbird', () => openTool('sales'), true), button('Done', async () => { await api(`lead-done/${slug}`, { id: l.id }); toast('Marked as done.'); await load(); })] : null));
}

const leads = () => [head('Leads', 'People from Sellbird. It drafts the answers, and you approve them there.', ports[slug] ? button('Open Sellbird', () => openTool('sales')) : null),
  list('Waiting for you', data.leads.filter((l) => l.needs_you).map(lead), 'Nobody is waiting for an answer.'),
  list('Everyone', data.leads.filter((l) => !l.needs_you).map(lead), ports[slug] ? 'New people appear here when Sellbird finds them.' : 'Sellbird is not set up for this workspace yet. See docs/outreach.md.')];

const number = (value) => Math.round(value).toLocaleString();
const results = () => [head('Results', 'The latest numbers for each published post, most viewed first. They update once a day.'),
  data.results.length ? h('table', {}, h('thead', {}, h('tr', {}, ['Post', 'Views', 'Clicks', 'Replies', 'Likes'].map((name) => h('th', { scope: 'col' }, name)))),
    h('tbody', {}, data.results.map((r) => h('tr', {}, h('td', {}, h('h3', {}, r.title), h('div', { class: 'meta' }, r.caption.slice(0, 140))), ['views', 'clicks', 'replies', 'likes'].map((k) => h('td', {}, number(r[k])))))))
    : h('p', { class: 'empty' }, 'Numbers appear a day after your first post goes out.')];

// ---- Today ----

function today() {
  const waiting = data.briefs.filter((b) => ['draft', 'error'].includes(b.status));
  const people = data.leads.filter((l) => l.needs_you);
  const fresh = data.findings.filter((f) => f.status === 'new').length;
  const making = data.briefs.filter((b) => b.status === 'approved').length;
  const total = waiting.length + people.length;
  const health = h('div', { class: 'notice', hidden: true });
  api('health').then((all) => {
    const broken = all.filter((x) => !x.ready);
    health.hidden = !broken.length;
    health.replaceChildren(h('h2', {}, 'Not ready yet'), h('ul', {}, broken.map((x) => h('li', {}, `${x.name}: ${x.fix}`))), app ? h('p', {}, button('Open the start screen', () => app.setup())) : '');
  }).catch(() => {});
  return [head(total ? `${total} ${total === 1 ? 'thing needs' : 'things need'} you` : 'Nothing needs you',
    [making && `${making} being made now.`, fresh && `${fresh} new findings to look at.`].filter(Boolean).join(' '), fresh ? button('Look at findings', () => go(slug, 'research')) : null, button('New idea', () => editIdea(), !total)),
  health, people.length ? list('People waiting for an answer', people.map(lead)) : null,
  waiting.length || !people.length ? list('Ideas to approve', waiting.map(idea), 'All caught up. Ask Penny in Nod for ideas, or add one yourself.') : null];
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
  $('dialog').replaceChildren(h('h2', {}, title), ...content.flat(3).filter(Boolean));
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

async function settings() {
  const { brand: b, look, music, voices, sources, platforms } = await api(`settings/${slug}`);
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
      research: { ...b.research, sources: sources.filter((s) => f[`source-${s}`].checked), searches: lines(f.searches.value) } };
    if (found) {
      save.channels = found.filter((c) => f[`channel-${c.id}`]?.checked).map((c) => ({ ...(b.channels || []).find((x) => x.postiz_channel_id === c.id), platform: c.platform, postiz_channel_id: c.id }));
    }
    try { await api(`settings/${slug}`, save); toast('Saved.'); await load(); } catch (error) { form.querySelector('.problem').textContent = error.message; }
  } },
  text('name', 'Name', b.name), area('audience', 'Who is it for?', b.audience), area('offer', 'What does it offer them?', b.offer), text('tone', 'How should it sound?', b.tone),
  h('div', { class: 'pair' }, text('language', 'Language', b.language || 'English')),
  h('fieldset', {}, h('legend', {}, 'What the AI may say'),
    area('facts', 'True facts, one per line', (b.facts || []).join('\n'), 'The AI uses these and nothing else. Only add what you can prove.'),
    area('banned', 'Never say, one per line', (b.banned_claims || []).join('\n'), 'A post with one of these is stopped.')),
  h('fieldset', {}, h('legend', {}, 'Where it posts'), channels),
  h('fieldset', {}, h('legend', {}, 'Look and sound'),
    h('div', { class: 'pair' }, colour('background', 'Main colour', colours.background), colour('ink', 'Text colour', colours.text), colour('accent', 'Accent colour', colours.accent)),
    h('div', { class: 'pair' }, choose('voice', 'Voice in videos', [...speaks.map((v) => [v, v.slice(3).replace(/^./, (c) => c.toUpperCase()) + (v[1] === 'f' ? ', woman' : ', man') + (v[0] === 'b' ? ', British' : '')]), ['none', 'No voice']], sound.voice || speaks[0] || 'none'),
      choose('music', 'Music in videos', [...new Set([...music, sound.music])].map((m) => [m, m === 'none' ? 'No music' : m.replace(/^./, (c) => c.toUpperCase())]), sound.music)),
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'effects', checked: sound.effects }), 'Soft sound when the scene changes')),
  h('fieldset', {}, h('legend', {}, 'Research'), area('searches', 'Usual topics, one per line, five at most', (b.research?.searches || []).join('\n')),
    h('div', { class: 'field' }, h('span', { class: 'name' }, 'Where to look'), sources.map((s) => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: `source-${s}`, checked: (b.research?.sources || ['reddit', 'hackernews']).includes(s) }), s)))),
  h('fieldset', {}, h('legend', {}, 'This workspace'), h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'active', checked: b.active !== false }), 'Switched on. When it is off, nothing is made or drafted for it.')),
  h('div', { class: 'end' }, h('span', { class: 'problem', role: 'alert' }), h('button', { class: 'button main' }, 'Save settings')));
  $('page').replaceChildren(head('Settings', 'Everything the agents know about this venture. Sales settings are in its brand file.'), form);
  try {
    const all = await api('channels');
    const mine = all.filter((c) => c.group === b.postiz_group && platforms.includes(c.platform)), used = (b.channels || []).map((c) => c.postiz_channel_id);
    found = mine;
    channels.replaceChildren(h('span', { class: 'name' }, 'Channels'),
      ...mine.map((c) => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: `channel-${c.id}`, checked: used.includes(c.id) }), `${c.name} (${c.platform})${c.broken ? ', reconnect it in Postiz' : ''}`)),
      h('small', {}, mine.length ? `Only channels in the Postiz group "${b.postiz_group}" are shown, so ventures never mix.` : `Connect a channel in Postiz and put it in a group named "${b.postiz_group}". Then it appears here.`));
  } catch (error) { if (error.message) channels.replaceChildren(h('span', { class: 'name' }, 'Channels'), h('small', {}, error.message)); }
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
