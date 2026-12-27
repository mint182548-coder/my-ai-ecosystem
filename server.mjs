import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = __dirname;
const DATA_FILE = path.join(ROOT_DIR, 'data', 'ecosystem.json');
const DASHBOARD_DIR = path.join(ROOT_DIR, 'dashboard');
const ALLOWED_MD_DIRS = ['memory', 'rules'];
const PORT = Number(process.env.PORT || 4321);

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.mp4': 'video/mp4'
};

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload, null, 2);
  res.writeHead(statusCode, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store'
  });
  res.end(body);
}

async function readRequestBody(req) {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.length;
    if (total > 2 * 1024 * 1024) {
      throw new Error('Request payload too large');
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

function resolveSafeMdPath(relPath) {
  if (!relPath || typeof relPath !== 'string') return null;
  const normalized = relPath.replace(/\\/g, '/').replace(/^\/+/, '');
  const parts = normalized.split('/');
  if (parts.length !== 2) return null;
  const [folder, filename] = parts;
  if (!ALLOWED_MD_DIRS.includes(folder)) return null;
  if (!/^[a-zA-Z0-9._-]+\.md$/.test(filename)) return null;
  const abs = path.resolve(ROOT_DIR, folder, filename);
  const allowedBase = path.resolve(ROOT_DIR, folder);
  if (!abs.startsWith(allowedBase + path.sep)) return null;
  return { abs, rel: `${folder}/${filename}`, folder, filename };
}

async function listMarkdownFiles() {
  const results = [];
  const now = Date.now();
  for (const folder of ALLOWED_MD_DIRS) {
    const dirPath = path.join(ROOT_DIR, folder);
    let entries = [];
    try {
      entries = await fs.readdir(dirPath, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      if (!entry.isFile() || !entry.name.endsWith('.md')) continue;
      const abs = path.join(dirPath, entry.name);
      const [stat, content] = await Promise.all([
        fs.stat(abs),
        fs.readFile(abs, 'utf8')
      ]);
      const lines = content.split(/\r?\n/).length;
      const approxTokens = Math.ceil(content.length / 3.5);
      const daysOld = Math.floor((now - stat.mtimeMs) / (1000 * 60 * 60 * 24));
      results.push({
        path: `${folder}/${entry.name}`,
        folder,
        name: entry.name,
        lines,
        sizeBytes: stat.size,
        approxTokens,
        updatedAt: stat.mtime.toISOString(),
        daysOld,
        needsPrune: folder === 'memory' && daysOld >= 14,
        content
      });
    }
  }
  results.sort((a, b) => a.path.localeCompare(b.path));
  return results;
}

async function handleApi(req, res, urlObj) {
  const pathname = urlObj.pathname;

  if (req.method === 'GET' && pathname === '/api/state') {
    const [rawData, files] = await Promise.all([
      fs.readFile(DATA_FILE, 'utf8'),
      listMarkdownFiles()
    ]);
    return sendJson(res, 200, {
      ecosystem: JSON.parse(rawData),
      files
    });
  }

  if (req.method === 'PUT' && pathname === '/api/state') {
    const raw = await readRequestBody(req);
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || !parsed.user) {
      return sendJson(res, 400, { error: 'Invalid ecosystem payload' });
    }
    await fs.writeFile(DATA_FILE, JSON.stringify(parsed, null, 2) + '\n', 'utf8');
    const files = await listMarkdownFiles();
    return sendJson(res, 200, { ok: true, ecosystem: parsed, files });
  }

  if (req.method === 'POST' && pathname === '/api/memory/save') {
    const raw = await readRequestBody(req);
    const body = JSON.parse(raw);
    const target = resolveSafeMdPath(body?.path);
    if (!target || typeof body?.content !== 'string') {
      return sendJson(res, 400, { error: 'Invalid file update request' });
    }
    await fs.writeFile(target.abs, body.content, 'utf8');
    const files = await listMarkdownFiles();
    return sendJson(res, 200, { ok: true, path: target.rel, files });
  }

  if (req.method === 'GET' && pathname === '/api/file') {
    const target = resolveSafeMdPath(urlObj.searchParams.get('path'));
    if (!target) {
      return sendJson(res, 400, { error: 'Invalid markdown file path' });
    }
    const content = await fs.readFile(target.abs, 'utf8');
    const stat = await fs.stat(target.abs);
    return sendJson(res, 200, {
      path: target.rel,
      name: target.filename,
      folder: target.folder,
      content,
      updatedAt: stat.mtime.toISOString()
    });
  }

  if (req.method === 'PUT' && pathname === '/api/file') {
    const raw = await readRequestBody(req);
    const body = JSON.parse(raw);
    const target = resolveSafeMdPath(body?.path);
    if (!target || typeof body?.content !== 'string') {
      return sendJson(res, 400, { error: 'Invalid file update request' });
    }
    await fs.writeFile(target.abs, body.content, 'utf8');
    const files = await listMarkdownFiles();
    return sendJson(res, 200, { ok: true, path: target.rel, files });
  }

  if (req.method === 'POST' && pathname === '/api/prune-stamp') {
    const raw = await readRequestBody(req);
    const body = JSON.parse(raw || '{}');
    const note = typeof body.note === 'string' && body.note.trim()
      ? body.note.trim()
      : 'Pruned outdated items and verified active Loop 1 / Loop 2 / Content tracker memory';
    const target = resolveSafeMdPath('memory/learnings-pruned.md');
    const today = new Date().toISOString().slice(0, 10);
    const existing = await fs.readFile(target.abs, 'utf8');
    const updated = `${existing.trimEnd()}\n- \`${today}\`: ${note}\n`;
    await fs.writeFile(target.abs, updated, 'utf8');
    const files = await listMarkdownFiles();
    return sendJson(res, 200, { ok: true, files });
  }

  return sendJson(res, 404, { error: 'Not found' });
}

async function handleStatic(res, pathname) {
  let resolved;
  if (pathname.startsWith('/studio/output/') || pathname.startsWith('/studio/assets/')) {
    const baseStudio = path.resolve(ROOT_DIR, 'studio');
    resolved = path.resolve(ROOT_DIR, '.' + pathname);
    if (!resolved.startsWith(baseStudio + path.sep)) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }
  } else {
    const cleanPath = pathname === '/' ? '/index.html' : pathname;
    resolved = path.resolve(DASHBOARD_DIR, '.' + cleanPath);
    if (!resolved.startsWith(path.resolve(DASHBOARD_DIR) + path.sep) && resolved !== path.resolve(DASHBOARD_DIR, 'index.html')) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }
  }
  try {
    const content = await fs.readFile(resolved);
    const ext = path.extname(resolved).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME_TYPES[ext] || 'application/octet-stream' });
    res.end(content);
  } catch {
    res.writeHead(404);
    res.end('Not found');
  }
}

const server = http.createServer(async (req, res) => {
  try {
    const urlObj = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    if (urlObj.pathname.startsWith('/api/')) {
      await handleApi(req, res, urlObj);
      return;
    }
    await handleStatic(res, urlObj.pathname);
  } catch (err) {
    console.error(err);
    sendJson(res, 500, { error: err.message || 'Internal server error' });
  }
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`My AI Ecosystem Dashboard running at http://localhost:${PORT}`);
});
