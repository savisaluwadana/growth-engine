const $ = (id) => document.getElementById(id);
const make = (tag, text, name) => { const node = document.createElement(tag); node.textContent = text; if (name) node.className = name; return node; };

async function act(action, label) {
  $('problem').textContent = '';
  $('log').hidden = false;
  $('log').textContent = '';
  for (const b of document.querySelectorAll('button')) b.disabled = true;
  if (label) $('title').textContent = label;
  try { await action(); } catch (error) { $('problem').textContent = error.message.replace(/^Error invoking remote method '[^']*': (Error: )?/, ''); }
  for (const b of document.querySelectorAll('button')) b.disabled = false;
  await show();
}
const button = (text, action, main) => { const b = make('button', text, main ? 'main' : ''); b.onclick = action; return b; };

async function show() {
  const s = await window.start.state();
  const needs = [['Growth Engine folder', s.repo, s.repo || 'Choose it'], ['Docker Desktop', s.docker, s.docker ? (s.dockerRuns ? 'Running' : 'Installed') : 'Get it from docker.com'],
    ['Python 3.12 or newer', s.python, s.python ? 'Installed' : 'Get it from python.org']];
  $('needs').replaceChildren(...needs.map(([name, ok, text]) => { const row = make('li', '', ok ? 'ok' : ''); row.append(make('span', name), make('span', text)); return row; }));
  const able = needs.every(([, ok]) => ok);
  $('title').textContent = s.running && s.ready ? 'Growth Engine is running' : able ? 'Ready to start' : 'A few things first';
  $('about').textContent = s.running && s.ready ? 'You can close this window. Posts still go out while your Mac is awake and the platform is on.' : s.ready ? 'Everything you had is still here.' : 'The first start downloads several GB and can take a long time. Later starts are quick.';
  $('main').replaceChildren(...[
    s.running && s.ready ? button('Open my workspaces', () => act(window.start.enter), true) : able ? button('Start', () => act(window.start.start, 'Starting'), true) : null,
    s.running ? button('Stop', () => act(window.start.stop, 'Stopping')) : null, button(s.repo ? 'Use another folder' : 'Choose folder', () => act(window.start.folder)),
    !s.docker ? button('Get Docker Desktop', () => window.start.visit('https://www.docker.com/products/docker-desktop/')) : null,
    !s.python ? button('Get Python', () => window.start.visit('https://www.python.org/downloads/')) : null].filter(Boolean));
  $('keys').hidden = !able;
  $('nod').hidden = !(s.running && s.ready);
  $('has-llm').textContent = s.keys.LLM_API_KEY ? 'saved' : '';
  $('has-postiz').textContent = s.keys.POSTIZ_API_KEY ? 'saved' : '';
  $('model').value ||= s.keys.LLM_MODEL;
  $('open-postiz').onclick = () => window.start.visit(s.postiz);
}

document.querySelector('form').onsubmit = (event) => {
  event.preventDefault();
  act(async () => {
    await window.start.keys({ LLM_API_KEY: $('llm').value, LLM_MODEL: $('model').value, POSTIZ_API_KEY: $('postiz').value });
    $('llm').value = ''; $('postiz').value = '';
  });
};
$('link').onclick = () => act(window.start.linkNod, 'Linking Nod');
$('show-key').onclick = async () => {
  const { address, key } = await window.start.nodKey();
  $('nod-address').textContent = address;
  $('nod-token').textContent = key || 'Link Nod first.';
  $('nod-details').hidden = false;
  $('nod-help').hidden = !key;
};
window.start.onLine((line) => { $('log').append(`${line}\n`); $('log').scrollTop = $('log').scrollHeight; });
show();
