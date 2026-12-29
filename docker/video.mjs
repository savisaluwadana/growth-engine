// POST /render with an HTML page, and get an MP4 back. One video at a time.
import { execFile } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const cli = process.env.HYPERFRAMES_CLI || './node_modules/.bin/hyperframes';
let last = Promise.resolve();

async function render(html) {
  const folder = await mkdtemp(join(tmpdir(), 'video-'));
  try {
    await writeFile(join(folder, 'index.html'), html);
    const output = join(folder, 'video.mp4');
    await new Promise((done, fail) => execFile(cli,
      ['render', folder, '--output', output, '--workers', '1', '--no-browser-gpu', '--quiet'],
      { timeout: 14 * 60 * 1000, maxBuffer: 20e6 },
      (error, out, err) => (error ? fail(new Error(`${err || out || error.message}`.slice(-600))) : done())));
    return await readFile(output);
  } finally {
    await rm(folder, { recursive: true, force: true });
  }
}

createServer((request, response) => {
  if (request.method === 'GET' && request.url === '/health') return response.end('ok');
  if (request.method !== 'POST' || request.url !== '/render') return response.writeHead(404).end();
  const parts = [];
  let size = 0;
  request.on('data', (part) => { size += part.length; if (size > 2e6) request.destroy(); else parts.push(part); });
  request.on('end', () => {
    last = last.then(async () => {
      try {
        const video = await render(Buffer.concat(parts).toString('utf8'));
        response.writeHead(200, { 'Content-Type': 'video/mp4', 'Content-Length': video.length }).end(video);
      } catch (error) {
        console.error(error.message);
        response.writeHead(500, { 'Content-Type': 'text/plain' }).end(error.message);
      }
    });
  });
}).listen(Number(process.env.PORT || 3060), process.env.HOST || '0.0.0.0');
