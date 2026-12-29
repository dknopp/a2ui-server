import assert from 'node:assert/strict';
import {mkdtemp, rm} from 'node:fs/promises';
import {request} from 'node:http';
import type {AddressInfo} from 'node:net';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {after, before, test} from 'node:test';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import {createHttpServer} from '../server/http.ts';
import {SurfaceStore} from '../server/store.ts';

let folder: string;
let port: number;
let store: SurfaceStore;
let server: ReturnType<typeof createHttpServer>;
let client: Client;

const freePort = () =>
  new Promise<number>(resolve => {
    const probe = createServer().listen(0, '127.0.0.1', () => {
      const free = (probe.address() as AddressInfo).port;
      probe.close(() => resolve(free));
    });
  });

before(async () => {
  folder = await mkdtemp(join(tmpdir(), 'a2ui-test-'));
  port = await freePort();
  store = new SurfaceStore(folder);
  await store.load();
  server = createHttpServer({store, port, pageFolder: join(import.meta.dirname, '../web')});
  await new Promise<void>(resolve => server.listen(port, '127.0.0.1', resolve));
  client = new Client({name: 'test', version: '1'});
  await client.connect(new StreamableHTTPClientTransport(new URL(`http://127.0.0.1:${port}/mcp`)) as never);
});

after(async () => {
  await client.close();
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
  await rm(folder, {recursive: true, force: true});
});

async function call(name: string, args: Record<string, unknown> = {}): Promise<{error: boolean; text: string}> {
  const result = (await client.callTool({name, arguments: args})) as {isError?: boolean; content: Array<{text: string}>};
  return {error: result.isError === true, text: result.content[0]!.text};
}

const form = (id: string) =>
  call('render', {
    surface_id: id,
    title: 'Form',
    components: [
      {id: 'root', component: 'Column', children: ['name', 'send']},
      {id: 'name', component: 'TextField', label: 'Name', value: {'@path': '/name'}},
      {id: 'send', component: 'Button', child: 'label', action: {event: {name: 'submit'}}},
      {id: 'label', component: 'Text', text: 'Send'},
    ],
    data: {name: ''},
  });

const act = (surfaceId: string, name: string) =>
  fetch(`http://127.0.0.1:${port}/api/actions`, {
    method: 'POST',
    body: JSON.stringify({surfaceId, name, sourceComponentId: 'send', context: {}, data: {name: 'Ada'}}),
  });

test('render returns the URL; a bad surface returns a readable tool error', async () => {
  const shown = await form('form');
  assert.equal(JSON.parse(shown.text).url, `http://127.0.0.1:${port}/#/form`);
  const bad = await call('render', {surface_id: 'bad', title: 'Bad', components: [{id: 'root', component: 'Nope'}]});
  assert.equal(bad.error, true);
  assert.match(bad.text, /Unknown component type 'Nope'/);
});

test('wait_for_action returns as soon as the user acts, and returns each action once', async () => {
  await form('wait');
  const waiting = call('wait_for_action', {surface_id: 'wait', timeout_seconds: 10});
  while (!store.status('wait').waiting) await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(((await (await act('wait', 'submit')).json()) as {waiting: boolean}).waiting, true);
  const result = JSON.parse((await waiting).text);
  assert.equal(result.actions[0].name, 'submit');
  assert.deepEqual(result.actions[0].data, {name: 'Ada'});
  assert.deepEqual(JSON.parse((await call('wait_for_action', {surface_id: 'wait', timeout_seconds: 0})).text), {status: 'timeout'});
  assert.deepEqual(JSON.parse((await call('read_surface', {surface_id: 'wait'})).text).data, {name: 'Ada'});
});

test('an action taken while nobody waits is kept, also across a restart', async () => {
  await form('later');
  await act('later', 'submit');
  const restarted = new SurfaceStore(folder);
  await restarted.load();
  assert.equal(restarted.get('later').actions.length, 1);
  assert.equal(JSON.parse((await call('wait_for_action', {surface_id: 'later'})).text).status, 'action');
});

test('a wait the client abandons does not swallow the next action', async () => {
  await form('gone');
  const controller = new AbortController();
  const abandoned = fetch(`http://127.0.0.1:${port}/mcp`, {
    method: 'POST',
    signal: controller.signal,
    headers: {'Content-Type': 'application/json', Accept: 'application/json, text/event-stream'},
    body: JSON.stringify({jsonrpc: '2.0', id: 1, method: 'tools/call', params: {name: 'wait_for_action', arguments: {surface_id: 'gone', timeout_seconds: 60}}}),
  }).then(response => response.text()).catch(() => undefined);
  while (!store.status('gone').waiting) await new Promise(resolve => setTimeout(resolve, 5));
  controller.abort();
  await abandoned;
  const deadline = Date.now() + 5000;
  while (store.status('gone').waiting && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(store.status('gone').waiting, false);
  await act('gone', 'submit');
  assert.equal(store.status('gone').pending, 1);
});

const rename = (id: string, title: string) =>
  fetch(`http://127.0.0.1:${port}/api/surfaces/${id}`, {method: 'PATCH', body: JSON.stringify({title})});

test('a name the user chose survives rendering again, until Claude changes it on purpose', async () => {
  await form('named');
  assert.equal((await rename('named', '  My form ')).status, 200);
  assert.equal(store.get('named').title, 'My form');
  assert.match((await form('named')).text, /My form \(named by the user\)/);
  const restarted = new SurfaceStore(folder);
  await restarted.load();
  assert.equal(restarted.get('named').title, 'My form');
  await call('update', {surface_id: 'named', data: [{path: '/name', value: 'x'}]});
  assert.equal(store.get('named').title, 'My form');
  await call('update', {surface_id: 'named', title: 'Renamed by Claude'});
  await form('named');
  assert.equal(store.get('named').title, 'Form');
});

test('renaming keeps the data and uncollected actions, and refuses a bad name', async () => {
  await form('keep');
  await act('keep', 'submit');
  await rename('keep', 'Kept');
  assert.equal(store.status('keep').pending, 1);
  assert.deepEqual(store.get('keep').data, {name: 'Ada'});
  assert.equal((await rename('keep', '   ')).status, 400);
  assert.equal((await rename('keep', 'x'.repeat(121))).status, 400);
  assert.equal((await rename('nowhere', 'Name')).status, 404);
  assert.equal(store.get('keep').title, 'Kept');
});

test('an answered surface stays locked until Claude changes what it shows', async () => {
  await form('lock');
  assert.equal(store.status('lock').answered, false);
  await act('lock', 'submit');
  await call('wait_for_action', {surface_id: 'lock', timeout_seconds: 0});
  await rename('lock', 'Mine');
  const restarted = new SurfaceStore(folder);
  await restarted.load();
  assert.equal(restarted.status('lock').answered, true);
  await call('update', {surface_id: 'lock', data: [{path: '/name', value: 'Thanks'}]});
  assert.equal(store.status('lock').answered, false);
  await act('lock', 'submit');
  await form('lock');
  assert.equal(store.status('lock').answered, false);
});

const pin = (id: string, pinned: unknown) =>
  fetch(`http://127.0.0.1:${port}/api/surfaces/${id}`, {method: 'PATCH', body: JSON.stringify({pinned})});

const instructions = async () => {
  const client = new Client({name: 'test', version: '0'});
  await client.connect(new StreamableHTTPClientTransport(new URL(`http://127.0.0.1:${port}/mcp`)) as never);
  const given = client.getInstructions() ?? '';
  await client.close();
  return given;
};

test('new sessions are told which surfaces are pinned, and to keep them current', async () => {
  assert.doesNotMatch(await instructions(), /pinned/);
  await form('mine');
  await form('other');
  assert.equal((await pin('mine', true)).status, 200);
  const told = await instructions();
  assert.match(told, /- mine: "Form", last changed \d{4}-/);
  assert.match(told, /Keep them current without being asked/);
  assert.doesNotMatch(told, /- other:/);
  assert.match((await call('list_surfaces', {})).text, /"id": "mine",[^}]*"pinned": true/);
  await pin('mine', false);
  assert.doesNotMatch(await instructions(), /pinned/);
});

test('a pin survives rendering again, updates and a restart', async () => {
  await form('stay');
  await pin('stay', true);
  const {pinnedAt} = store.get('stay');
  await form('stay');
  await form('newer');
  await call('update', {surface_id: 'stay', data: [{path: '/name', value: 'x'}]});
  await pin('stay', true);
  assert.equal(store.get('stay').pinnedAt, pinnedAt);
  const restarted = new SurfaceStore(folder);
  await restarted.load();
  assert.equal(restarted.list()[0]!.id, 'stay');
  assert.equal((await pin('stay', 'yes')).status, 400);
  await pin('stay', false);
});

test('show asks the open pages to go to a surface', async () => {
  await form('look');
  const seen: string[] = [];
  const stop = store.subscribe((name, payload) => void (name === 'show' && seen.push((payload as {id: string}).id)));
  const show = (id: string) => fetch(`http://127.0.0.1:${port}/api/surfaces/${id}/show`, {method: 'POST'});
  assert.equal((await show('look')).status, 200);
  assert.equal((await show('nowhere')).status, 404);
  stop();
  assert.deepEqual(seen, ['look']);
});

test('delete removes the surface', async () => {
  await form('trash');
  await call('delete_surface', {surface_id: 'trash'});
  assert.match((await call('read_surface', {surface_id: 'trash'})).text, /No surface "trash"/);
});

const statusFor = (headers: Record<string, string>, path = '/api/health') =>
  new Promise<number>((resolve, reject) => {
    request({host: '127.0.0.1', port, path, headers}, response => {
      response.resume();
      resolve(response.statusCode!);
    })
      .on('error', reject)
      .end();
  });

test('refuses other hosts, other origins and paths outside the page folder', async () => {
  assert.equal(await statusFor({}), 200);
  assert.equal(await statusFor({Host: `localhost:${port}`, Origin: `http://localhost:${port}`}), 200);
  assert.equal(await statusFor({Host: 'evil.example'}), 403);
  assert.equal(await statusFor({Origin: 'https://evil.example'}), 403);
  assert.equal(await statusFor({Origin: 'null'}), 403);
  assert.equal(await statusFor({}, '/..%2fpackage.json'), 404);
  assert.equal(await statusFor({}, '/'), 200);
});

test('every session is pointed to the layouts when it connects', () => {
  assert.match(client.getInstructions() ?? '', /a2ui:show skill.*references\/patterns\.md.*task board/);
});
