// POST /speak with lines of text, and get spoken audio back.
// POST /render with an HTML page and its sounds, and get an MP4 back. One job at a time.
import { execFile } from 'node:child_process';
import { copyFile, mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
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
    if (!/^[a-z0-9-]+\.(wav|mp3|m4a)$/.test(name)) throw new Error('Wrong file name.');
    await writeFile(join(assets, name), Buffer.from(data, 'base64'));
  }
  for (const name of job.effects || []) {
    if (!/^[a-z0-9-]+$/.test(name)) throw new Error('Wrong effect name.');
    await copyFile(join(effects, `${name}.mp3`), join(assets, `${name}.mp3`));
  }
  if (job.music) {
    // Repeat the track to the length of the video, at one level, with a soft start and end.
    const source = job.music.file ? join(assets, job.music.file) : join(beds, `${job.music.name}.wav`);
    if (!/^[a-z0-9-]+(\.[a-z0-9]+)?$/.test(job.music.file || job.music.name)) throw new Error('Wrong music name.');
    const length = Number(job.music.seconds);
    await run('ffmpeg', ['-v', 'error', '-stream_loop', '-1', '-i', source, '-t', String(length), '-vn', '-af',
      `loudnorm=I=-20:TP=-3,afade=t=in:d=0.6,afade=t=out:st=${Math.max(0, length - 1.6)}:d=1.6`, '-ar', '48000', '-ac', '2', join(assets, 'music.wav')]);
  }
  const silent = !job.music && !Object.keys(job.files || {}).length;
  const first = join(folder, 'first.mp4');
  await run(cli, ['render', folder, '--output', first, '--workers', '1', '--no-browser-gpu', '--quiet']);
  if (silent) return readFile(first);
  // The same loudness for every video: about what Instagram and TikTok expect.
  const final = join(folder, 'final.mp4');
  await run('ffmpeg', ['-v', 'error', '-i', first, '-c:v', 'copy', '-af', 'loudnorm=I=-15:TP=-1.5:LRA=9', '-ar', '48000',
    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', final]);
  return readFile(final);
});

createServer((request, response) => {
  if (request.method === 'GET' && request.url === '/health') return response.end('ok');
  const work = request.method === 'POST' && { '/render': render, '/speak': speak }[request.url];
  if (!work) return response.writeHead(404).end();
  const parts = [];
  let size = 0;
  request.on('data', (part) => { size += part.length; if (size > 80e6) request.destroy(); else parts.push(part); });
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
