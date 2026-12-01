#!/usr/bin/env node
/**
 * Servidor estático SPA + proxy /api.
 * HTTP (80) redirige a HTTPS (443). HTTPS sirve la SPA y proxya /api al backend.
 * Uso:
 *   node scripts/serve-static.mjs --host 0.0.0.0 --port 80 --https-port 443 \
 *     --cert certs/dev.crt --key certs/dev.key --api http://127.0.0.1:8000
 * Para solo HTTP (dev): --port 5173 --api http://127.0.0.1:8000
 */
import { createServer as createHttpServer, request as httpRequest } from 'node:http';
import { createServer as createHttpsServer, request as httpsRequest } from 'node:https';
import { readFileSync } from 'node:fs';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
function arg(name, fallback) {
  const index = args.indexOf(`--${name}`);
  return index >= 0 && args[index + 1] ? args[index + 1] : fallback;
}

const host = arg('host', '0.0.0.0');
const port = Number(arg('port', '80'));
const httpsPort = Number(arg('https-port', arg('httpsPort', '443')));
const certPath = arg('cert', '');
const keyPath = arg('key', '');
let base = arg('base', '').replace(/^\/+|\/+$/g, '');
base = base ? `/${base}` : '';

/** Si se define --api, /api/* se reenvía al backend (mismo origen para la SPA). */
const apiUpstream = arg('api', '');
const upstream = apiUpstream ? new URL(apiUpstream) : null;
const httpsEnabled = Boolean(certPath && keyPath);

const root = resolve(fileURLToPath(new URL('../build', import.meta.url)));
const contentTypes = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.map': 'application/json; charset=utf-8'
};

const headers = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()'
};

function resolveTarget(pathname) {
  let decoded;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  const target = resolve(root, `.${decoded}`);
  if (target !== root && !target.startsWith(root + sep)) return null;
  return target;
}

function proxyApi(request, response, url) {
  if (!upstream) {
    response.writeHead(404, { 'Content-Type': 'application/json; charset=utf-8', ...headers });
    response.end(JSON.stringify({ detail: 'api_no_configurada' }));
    return;
  }
  const transport = upstream.protocol === 'https:' ? httpsRequest : httpRequest;
  const proxyHeaders = { ...request.headers };
  delete proxyHeaders.host;
  proxyHeaders.host = upstream.host;
  const upstreamRequest = transport(
    {
      protocol: upstream.protocol,
      hostname: upstream.hostname,
      port: upstream.port || (upstream.protocol === 'https:' ? 443 : 80),
      method: request.method,
      path: `${url.pathname}${url.search}`,
      headers: proxyHeaders
    },
    (upstreamResponse) => {
      response.writeHead(upstreamResponse.statusCode ?? 502, upstreamResponse.headers);
      upstreamResponse.pipe(response);
    }
  );
  upstreamRequest.on('error', () => {
    if (response.headersSent) {
      response.destroy();
      return;
    }
    response.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8', ...headers });
    response.end(JSON.stringify({ detail: 'backend_no_disponible' }));
  });
  request.pipe(upstreamRequest);
}

function shouldRedirectToHttps(url) {
  if (!httpsEnabled) return false;
  return true;
}

async function handleRequest(request, response, tls = false) {
  try {
    const proto = tls ? 'https' : 'http';
    const url = new URL(request.url ?? '/', `${proto}://${request.headers.host ?? 'localhost'}`);
    let pathname = url.pathname;

    // Redirigir HTTP -> HTTPS cuando TLS está activo (excepto que se desee permitir /api sin TLS; aquí redirigimos todo).
    if (!tls && shouldRedirectToHttps(url)) {
      const location = `https://${url.hostname}${httpsPort === 443 ? '' : ':' + httpsPort}${url.pathname}${url.search}`;
      response.writeHead(301, { Location: location, ...headers });
      response.end();
      return;
    }

    // La API va siempre en /api (no lleva el prefijo BASE_PATH de la SPA).
    if (pathname === '/api' || pathname.startsWith('/api/')) {
      proxyApi(request, response, url);
      return;
    }

    if (base) {
      if (pathname === base) {
        response.writeHead(302, { Location: `${base}/`, ...headers });
        response.end();
        return;
      }
      if (pathname !== base && !pathname.startsWith(`${base}/`)) {
        response.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8', ...headers });
        response.end('Not found');
        return;
      }
      pathname = pathname.slice(base.length) || '/';
    }

    let target = pathname === '/' ? join(root, 'index.html') : resolveTarget(pathname);
    if (!target) {
      response.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8', ...headers });
      response.end('Forbidden');
      return;
    }

    let info = null;
    try {
      info = await stat(target);
    } catch {
      info = null;
    }
    if (!info || info.isDirectory()) {
      if (extname(pathname)) {
        response.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8', ...headers });
        response.end('Not found');
        return;
      }
      target = join(root, 'index.html');
    }

    const body = await readFile(target);
    response.writeHead(200, {
      'Content-Type': contentTypes[extname(target)] ?? 'application/octet-stream',
      'Cache-Control': target.endsWith('index.html') ? 'no-cache, no-store, must-revalidate' : 'public, max-age=31536000, immutable',
      ...headers
    });
    response.end(body);
  } catch {
    if (!response.headersSent) {
      response.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8', ...headers });
    }
    response.end('Internal error');
  }
}

const prefix = base ? `${base}/` : '/';

if (httpsEnabled) {
  const baseDir = fileURLToPath(new URL('..', import.meta.url));
  const certFile = certPath.startsWith('/') ? certPath : resolve(process.cwd(), certPath);
  const keyFile = keyPath.startsWith('/') ? keyPath : resolve(process.cwd(), keyPath);
  const tlsOptions = {
    cert: readFileSync(certFile),
    key: readFileSync(keyFile)
  };
  createHttpsServer(tlsOptions, (req, res) => handleRequest(req, res, true)).listen(httpsPort, host, () => {
    console.log(`Dashboard HTTPS en https://${host}:${httpsPort}${prefix} (root=${root})`);
  });
  createHttpServer((req, res) => handleRequest(req, res, false)).listen(port, host, () => {
    console.log(`Redirect HTTP en http://${host}:${port}${prefix} -> https://:${httpsPort}`);
  });
} else {
  createHttpServer((req, res) => handleRequest(req, res, false)).listen(port, host, () => {
    console.log(`Dashboard estático en http://${host}:${port}${prefix} (root=${root})`);
  });
}
