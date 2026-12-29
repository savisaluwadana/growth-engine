// POST /speak with lines of text, and get spoken audio back.
// POST /look with a page without sound, and get its problems and one sheet of still pictures.
// POST /slides with a page that shows one slide per second, and get a PNG of each.
// POST /render with an HTML page and its sounds, and get an MP4 back. One job at a time.
import { execFile } from 'node:child_process';
import { copyFile, mkdir, mkdtemp, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const here = import.meta.dirname;
const cli = process.env.HYPERFRAMES_CLI || './node_modules/.bin/hyperframes';
const python = process.env.VOICE_PYTHON || '/opt/voice/bin/python';
const beds = process.env.BEDS || '/app/beds';
const effects = process.env.EFFECTS || '/app/node_modules/hyperframes/dist/skills/media-use/audio/assets/sfx';
let last = Promise.resolve();

const run = (command, args, input = '', minutes = 14) => new Promise((done, fail) => {
  const child = execFile(command, args, { timeout: minutes * 60 * 1000, maxBuffer: 20e6 },
    (error, out, err) => (error ? fail(new Error(`${err || out || error.message}`.slice(-600))) : done(out)));
  child.stdin.on('error', () => {});
  child.stdin.end(input);
});

async function inFolder(work) {
  const folder = await mkdtemp(join(tmpdir(), 'video-'));
  try { return await work(folder); } finally { await rm(folder, { recursive: true, force: true }); }
}

const speak = (job) => inFolder(async (folder) => {
  if (!Array.isArray(job.lines) || !/^[abefhip][fm]_[a-z]+$/.test(job.voice)) throw new Error('Wrong voice or lines.');
  const { seconds } = JSON.parse((await run(python, [join(here, 'sound.py'), 'speak', folder], JSON.stringify(job))).trim().split('\n').pop());
  return JSON.stringify({ lines: await Promise.all(seconds.map(async (s, n) => ({
    seconds: s, wav: (await readFile(join(folder, `voice-${n + 1}.wav`))).toString('base64') }))) });
});

const render = (job) => inFolder(async (folder) => {
  const assets = join(folder, 'assets');
  await mkdir(assets);
  await writeFile(join(folder, 'index.html'), job.html);
  for (const [name, data] of Object.entries(job.files || {})) {
    if (!/^[a-z0-9-]+\.(wav|mp3|m4a|png|jpg|webp|mp4|webm)$/.test(name)) throw new Error('Wrong file name.');
    await writeFile(join(assets, name), Buffer.from(data, 'base64'));
  }
  for (const name of job.effects || []) {
    if (!/^[a-z0-9-]+$/.test(name)) throw new Error('Wrong effect name.');
    await copyFile(join(effects, `${name}.mp3`), join(assets, `${name}.mp3`));
  }
  if (job.clip) {
    // Any size and length becomes 1080 x 1920, without its own sound, repeated until the scene ends.
    if (!/^raw-clip\.(mp4|webm)$/.test(job.clip.file)) throw new Error('Wrong clip name.');
    await run('ffmpeg', ['-v', 'error', '-stream_loop', '-1', '-i', join(assets, job.clip.file), '-t', String(Number(job.clip.seconds) + 0.2), '-an',
      '-vf', 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30', '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', '-g', '15', '-pix_fmt', 'yuv420p', join(assets, 'clip.mp4')]);
  }
  if (job.music) {
    // Repeat the track to the length of the video, at one level, with a soft start and end.
    const source = job.music.file ? join(assets, job.music.file) : join(beds, `${job.music.name}.wav`);
    if (!/^[a-z0-9-]+(\.[a-z0-9]+)?$/.test(job.music.file || job.music.name)) throw new Error('Wrong music name.');
    const length = Number(job.music.seconds);
    await run('ffmpeg', ['-v', 'error', '-stream_loop', '-1', '-i', source, '-t', String(length), '-vn', '-af',
      `loudnorm=I=-20:TP=-3,afade=t=in:d=0.6,afade=t=out:st=${Math.max(0, length - 1.6)}:d=1.6`, '-ar', '48000', '-ac', '2', join(assets, 'music.wav')]);
  }
  const silent = !job.music && !(job.effects || []).length && !Object.keys(job.files || {}).some((name) => name.startsWith('voice-'));
  const first = join(folder, 'first.mp4');
  await run(cli, ['render', folder, '--output', first, '--workers', '1', '--no-browser-gpu', '--quiet']);
  if (silent) return readFile(first);
  // The same loudness for every video: about what Instagram and TikTok expect.
  const final = join(folder, 'final.mp4');
  await run('ffmpeg', ['-v', 'error', '-i', first, '-c:v', 'copy', '-af', 'loudnorm=I=-15:TP=-1.5:LRA=9', '-ar', '48000',
    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', final]);
  return readFile(final);
});

const look = (job) => inFolder(async (folder) => {
  if (!Array.isArray(job.at) || !job.at.length || job.at.length > 12 || !job.at.every((t) => Number.isFinite(t) && t >= 0)) throw new Error('Wrong times.');
  await writeFile(join(folder, 'index.html'), job.html);
  const at = job.at.join(',');
  // It ends with an error code when it finds problems, so the report is read either way.
  const report = await new Promise((done, fail) => {
    execFile(cli, ['check', folder, '--json', '--at', at, '--no-craft', '--no-cache', '--no-browser-gpu'], { timeout: 180000, maxBuffer: 50e6 },
      (error, out, err) => { try { done(JSON.parse(out.slice(out.indexOf('{')))); } catch { fail(new Error(`${err || error?.message}`.slice(-600))); } });
  });
  const found = Object.values(report).flatMap((part) => part?.findings || []);
  // Words that are cut off or cannot be read must be fixed. Words close to the buttons of an app are only a hint.
  const tall = job.height !== 1350;
  // A slide is on screen for one second here, so words outside its edge are only called "info". On a picture they are always wrong.
  const lost = (f) => (!tall && f.code === 'canvas_overflow') || (f.code === 'outside_safe_zone' && f.rect && (f.rect.left < 40 || f.rect.right > 1040 || f.rect.top < (tall ? 130 : 40) || f.rect.bottom > (tall ? 1720 : 1310)))
    || Number(/^Contrast is ([\d.]+):1/.exec(f.message)?.[1] ?? 9) < 2.5;
  const say = (level) => [...new Set(found.filter((f) => (f.severity === 'error' || lost(f) ? 'error' : f.severity) === level && f.code !== 'nested_structure_needs_subcomposition')
    .filter((f) => tall || level === 'error')
    .map((f) => `${f.selector ? `${f.selector}: ` : ''}${f.message}${f.fixHint ? ` ${f.fixHint}` : ''}`.slice(0, 400)))].slice(0, 12);
  const shots = join(folder, 'shots');
  await run(cli, ['snapshot', folder, '--at', at, '--no-end', '--no-browser-gpu', '-o', shots], '', 3);
  const sheet = join(folder, 'sheet.jpg');
  await run('ffmpeg', ['-v', 'error', '-pattern_type', 'glob', '-i', join(shots, 'frame-*.png'), '-vf',
    `scale=360:640,tile=${Math.min(4, job.at.length)}x${Math.ceil(job.at.length / 4)}:padding=12:color=gray`, '-frames:v', '1', '-q:v', '3', sheet]);
  return JSON.stringify({ errors: say('error'), hints: say('warning'), sheet: (await readFile(sheet)).toString('base64') });
});

const slides = (job) => inFolder(async (folder) => {
  if (!Number.isInteger(job.count) || job.count < 1 || job.count > 10) throw new Error('Wrong number of slides.');
  await mkdir(join(folder, 'assets'));
  await writeFile(join(folder, 'index.html'), job.html);
  for (const [name, data] of Object.entries(job.files || {})) {
    if (!/^picture-\d+\.(png|jpg|webp)$/.test(name)) throw new Error('Wrong file name.');
    await writeFile(join(folder, 'assets', name), Buffer.from(data, 'base64'));
  }
  const shots = join(folder, 'shots');
  await run(cli, ['snapshot', folder, '--at', Array.from({ length: job.count }, (_, n) => n + 0.5).join(','), '--no-end', '--no-browser-gpu', '-o', shots], '', 5);
  const names = (await readdir(shots)).filter((n) => /^frame-.*\.png$/.test(n)).sort();
  if (names.length !== job.count) throw new Error(`There are ${names.length} pictures instead of ${job.count}.`);
  return JSON.stringify({ slides: await Promise.all(names.map(async (n) => (await readFile(join(shots, n))).toString('base64'))) });
});

createServer((request, response) => {
  if (request.method === 'GET' && request.url === '/health') return response.end('ok');
  const work = request.method === 'POST' && { '/render': render, '/speak': speak, '/look': look, '/slides': slides }[request.url];
  if (!work) return response.writeHead(404).end();
  const parts = [];
  let size = 0;
  request.on('data', (part) => { size += part.length; if (size > 400e6) request.destroy(); else parts.push(part); });
  request.on('end', () => {
    last = last.then(async () => {
      try {
        const result = await work(JSON.parse(Buffer.concat(parts).toString('utf8')));
        response.writeHead(200, { 'Content-Type': work === render ? 'video/mp4' : 'application/json' }).end(result);
      } catch (error) {
        console.error(error.message);
        response.writeHead(500, { 'Content-Type': 'text/plain' }).end(error.message);
      }
    });
  });
}).listen(Number(process.env.PORT || 3060), process.env.HOST || '0.0.0.0');
