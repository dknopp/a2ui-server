/** One HTTP server: the page, its event stream and actions, and the MCP endpoint. */
import {createReadStream} from 'node:fs';
import {stat} from 'node:fs/promises';
import {createServer, type IncomingMessage, type Server, type ServerResponse} from 'node:http';
import {extname, join, normalize, sep} from 'node:path';
import {StreamableHTTPServerTransport} from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import {z} from 'zod';
import {MAX_TITLE_LENGTH, type ActionReport} from '../shared/protocol.ts';
import {createMcpServer} from './mcp.ts';
import {NotFoundError, type SurfaceStore} from './store.ts';

const MAX_BODY_BYTES = 8 * 1024 * 1024;
const HEARTBEAT_MS = 20_000;

const CONTENT_TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
};

// Surfaces are written by a model that may be quoting untrusted text, so the page can't load or send anything elsewhere.
const PAGE_HEADERS = {
  'Content-Security-Policy':
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; " +
    "img-src 'self' data:; media-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
};

const ActionBody = z.object({
  surfaceId: z.string(),
  name: z.string(),
  sourceComponentId: z.string(),
  context: z.record(z.string(), z.unknown()),
  data: z.record(z.string(), z.unknown()),
});

const ChangeBody = z
  .object({title: z.string().trim().min(1).max(MAX_TITLE_LENGTH), pinned: z.boolean()})
  .partial()
  .strict();

class HttpError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function sendJson(response: ServerResponse, status: number, body: unknown): void {
  response.writeHead(status, {'Content-Type': 'application/json'}).end(JSON.stringify(body));
}

async function readJson(request: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) throw new HttpError(413, 'Request body is too large');
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new HttpError(400, 'Request body is not valid JSON');
  }
}

/**
 * Only this machine's own page and local programs may call the server. Checking Host stops DNS rebinding;
 * checking Origin stops other websites the user visits from posting to localhost.
 */
function assertLocal(request: IncomingMessage, port: number): void {
  const hosts = [`127.0.0.1:${port}`, `localhost:${port}`];
  if (!hosts.includes(request.headers.host ?? '')) throw new HttpError(403, 'Host not allowed');
  const {origin} = request.headers;
  if (origin !== undefined && !hosts.some(host => origin === `http://${host}`)) {
    throw new HttpError(403, 'Origin not allowed');
  }
}

async function sendFile(response: ServerResponse, folder: string, urlPath: string): Promise<void> {
  const path = normalize(join(folder, urlPath === '/' ? 'index.html' : decodeURIComponent(urlPath)));
  if (!path.startsWith(folder + sep)) throw new HttpError(404, 'Not found');
  const found = await stat(path).catch(() => undefined);
  if (!found?.isFile()) throw new HttpError(404, 'Not found');
  response.writeHead(200, {
    ...PAGE_HEADERS,
    'Content-Type': CONTENT_TYPES[extname(path)] ?? 'application/octet-stream',
    'Content-Length': found.size,
    'Cache-Control': urlPath.startsWith('/assets/') ? 'public, max-age=31536000, immutable' : 'no-cache',
  });
  createReadStream(path).pipe(response);
}

function streamEvents(response: ServerResponse, store: SurfaceStore): void {
  response.writeHead(200, {'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store'});
  const send = (name: string, payload: unknown) => response.write(`event: ${name}\ndata: ${JSON.stringify(payload)}\n\n`);
  send('snapshot', store.snapshot());
  const unsubscribe = store.subscribe(send);
  const heartbeat = setInterval(() => response.write(': keep-alive\n\n'), HEARTBEAT_MS);
  response.on('close', () => {
    clearInterval(heartbeat);
    unsubscribe();
  });
}

/** Stateless MCP: a server per request, so restarting the container never strands a client's session. */
async function handleMcp(
  request: IncomingMessage,
  response: ServerResponse,
  store: SurfaceStore,
  publicUrl: string,
): Promise<void> {
  if (request.method !== 'POST') {
    response.setHeader('Allow', 'POST');
    throw new HttpError(405, 'Method not allowed');
  }
  const body = await readJson(request);
  const server = createMcpServer(store, publicUrl);
  const transport = new StreamableHTTPServerTransport({sessionIdGenerator: undefined});
  response.on('close', () => void server.close());
  await server.connect(transport as never);
  await transport.handleRequest(request, response, body);
}

export function createHttpServer(options: {store: SurfaceStore; pageFolder: string; port: number}): Server {
  const {store, pageFolder, port} = options;
  const publicUrl = `http://127.0.0.1:${port}`;

  const route = async (request: IncomingMessage, response: ServerResponse): Promise<void> => {
    assertLocal(request, port);
    const {pathname} = new URL(request.url ?? '/', publicUrl);
    const method = request.method ?? 'GET';
    if (pathname === '/mcp') return handleMcp(request, response, store, publicUrl);
    if (pathname === '/api/health') return sendJson(response, 200, {status: 'ok'});
    if (pathname === '/api/events' && method === 'GET') return streamEvents(response, store);
    if (pathname === '/api/actions' && method === 'POST') {
      const parsed = ActionBody.safeParse(await readJson(request));
      if (!parsed.success) throw new HttpError(400, 'Not a valid action');
      return sendJson(response, 200, await store.addAction(parsed.data as ActionReport));
    }
    const surface = /^\/api\/surfaces\/([a-z0-9-]+)$/.exec(pathname);
    if (surface && method === 'DELETE') {
      await store.delete(surface[1]!);
      return sendJson(response, 200, {});
    }
    if (surface && method === 'PATCH') {
      const parsed = ChangeBody.safeParse(await readJson(request));
      if (!parsed.success) throw new HttpError(400, `Send a title of 1 to ${MAX_TITLE_LENGTH} characters, or pinned as true or false`);
      const {title, pinned} = parsed.data;
      if (title !== undefined) await store.rename(surface[1]!, title);
      if (pinned !== undefined) await store.pin(surface[1]!, pinned);
      return sendJson(response, 200, {});
    }
    const shown = /^\/api\/surfaces\/([a-z0-9-]+)\/show$/.exec(pathname);
    if (shown && method === 'POST') {
      store.show(shown[1]!);
      return sendJson(response, 200, {});
    }
    if (method === 'GET' && !pathname.startsWith('/api/')) return sendFile(response, pageFolder, pathname);
    throw new HttpError(404, 'Not found');
  };

  return createServer((request, response) => {
    route(request, response).catch((error: Error) => {
      const status = error instanceof HttpError ? error.status : error instanceof NotFoundError ? 404 : 500;
      if (status === 500) console.error(error);
      if (response.headersSent) response.destroy();
      else sendJson(response, status, {error: status === 500 ? 'Internal error' : error.message});
    });
  });
}
