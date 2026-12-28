import {join, resolve} from 'node:path';
import {createHttpServer} from './http.ts';
import {SurfaceStore} from './store.ts';

const port = Number(process.env.A2UI_PORT ?? 8780);
const host = process.env.A2UI_HOST ?? '127.0.0.1';
const store = new SurfaceStore(join(resolve(process.env.A2UI_DATA_DIR ?? 'data'), 'surfaces'));
await store.load();

const server = createHttpServer({store, port, pageFolder: resolve(import.meta.dirname, '../dist')});
server.on('error', error => {
  console.error(error.message);
  process.exit(1);
});
server.listen(port, host, () => console.log(`a2ui listening on ${host}:${port} with ${store.list().length} surface(s)`));

for (const signal of ['SIGTERM', 'SIGINT'] as const) {
  process.on(signal, () => {
    server.close(() => process.exit(0));
    server.closeAllConnections(); // event streams never end by themselves
  });
}
