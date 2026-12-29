const given = new URLSearchParams(location.search);
const slug = given.get('slug');
const [title, about, command] = {
  chat: ['Nod is not linked yet', 'Open the start screen (Command and comma) and choose Link Nod. If it was linked before, start Docker Desktop and open this again.'],
  sales: ['Sellbird is not running', 'It did not start by itself. Run this in the Terminal to see why, then open this again.', `cd "${given.get('repo')}"\npython3 ge.py sellbird ${slug} dashboard`],
}[given.get('tool')] || ['This part is not running', 'It may still be starting. Wait a minute, then open it again. You can also press Start on the start screen (Command and comma).'];
document.getElementById('title').textContent = title;
document.getElementById('about').textContent = about;
if (command) { document.getElementById('log').textContent = command; document.getElementById('log').hidden = false; }
