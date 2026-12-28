/** Surfaces in memory, one JSON file each in the data folder, and the waiters for user actions. */
import {mkdir, readdir, readFile, rename, rm, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {byListOrder, type ActionReport, type A2uiMessage, type ServerEvents, type SurfaceStatus} from '../shared/protocol.ts';
import {
  buildSurface,
  createMessages,
  patchMessages,
  summary,
  updateSurface,
  type Component,
  type Data,
  type DataPatch,
  type Surface,
  type UserAction,
} from './surfaces.ts';

export type Listener = <Name extends keyof ServerEvents>(name: Name, payload: ServerEvents[Name]) => void;

const MAX_PENDING_ACTIONS = 100;

export class NotFoundError extends Error {}

export class SurfaceStore {
  readonly #folder: string;
  readonly #surfaces = new Map<string, Surface>();
  readonly #listeners = new Set<Listener>();
  readonly #waiters = new Map<string, Set<() => void>>();
  #writes: Promise<void> = Promise.resolve();

  constructor(folder: string) {
    this.#folder = folder;
  }

  async load(): Promise<void> {
    await mkdir(this.#folder, {recursive: true});
    for (const file of await readdir(this.#folder)) {
      if (!file.endsWith('.json')) continue;
      try {
        const surface = JSON.parse(await readFile(join(this.#folder, file), 'utf8')) as Surface;
        updateSurface(surface, {}); // still valid against this version's catalog?
        this.#surfaces.set(surface.id, surface);
      } catch (error) {
        console.error(`skipped ${file}: ${(error as Error).message}`);
      }
    }
  }

  list(): Surface[] {
    return [...this.#surfaces.values()].sort(byListOrder);
  }

  get(id: string): Surface {
    const surface = this.#surfaces.get(id);
    if (!surface) {
      throw new NotFoundError(`No surface "${id}". Existing: ${[...this.#surfaces.keys()].join(', ') || 'none'}`);
    }
    return surface;
  }

  async render(input: {id: string; title: string; components: Component[]; data: Data}): Promise<Surface> {
    const previous = this.#surfaces.get(input.id);
    const built = buildSurface({...input, previousRevision: previous?.revision});
    const named = previous?.titleByUser ? {title: previous.title, titleByUser: true} : {};
    const surface: Surface = {...built, ...named, pinnedAt: previous?.pinnedAt};
    await this.#save(surface);
    this.#emit('surface', {surface: summary(surface), messages: createMessages(surface), replaced: true});
    this.#emitStatus(surface.id);
    return surface;
  }

  async update(
    id: string,
    change: {title?: string; components?: Component[]; patches?: DataPatch[]},
  ): Promise<Surface> {
    const surface = updateSurface(this.get(id), change);
    await this.#save(surface);
    const messages: A2uiMessage[] = change.components?.length
      ? [{version: '1.0', updateComponents: {surfaceId: id, components: change.components}} as A2uiMessage]
      : [];
    messages.push(...patchMessages(id, change.patches ?? []));
    this.#emit('surface', {surface: summary(surface), messages, replaced: false});
    this.#emitStatus(id);
    return surface;
  }

  /** The user's own name for a surface. Its id, link and place in the list stay the same. */
  async rename(id: string, title: string): Promise<void> {
    await this.#setByUser(id, {title, titleByUser: true});
  }

  /** Keep a surface at the top of the list, or let it go. */
  async pin(id: string, pinned: boolean): Promise<void> {
    const pinnedAt = pinned ? (this.get(id).pinnedAt ?? new Date().toISOString()) : undefined;
    await this.#setByUser(id, {pinnedAt});
  }

  /** Change what the user decides about a surface, without touching what it shows. */
  async #setByUser(id: string, change: Pick<Partial<Surface>, 'title' | 'titleByUser' | 'pinnedAt'>): Promise<void> {
    const current = this.get(id);
    const surface = {...current, ...change, revision: current.revision + 1};
    await this.#save(surface);
    this.#emit('surface', {surface: summary(surface), messages: [], replaced: false});
  }

  show(id: string): void {
    this.#emit('show', {id: this.get(id).id});
  }

  async delete(id: string): Promise<void> {
    this.get(id);
    this.#surfaces.delete(id);
    await this.#enqueue(() => rm(this.#file(id), {force: true}));
    this.#emit('deleted', {id});
    this.#wake(id);
  }

  async addAction(report: ActionReport): Promise<SurfaceStatus> {
    const surface = this.get(report.surfaceId);
    const action: UserAction = {
      name: report.name,
      component: report.sourceComponentId,
      context: report.context,
      data: report.data,
      at: new Date().toISOString(),
    };
    const wasWaiting = this.status(surface.id).waiting;
    await this.#save({...surface, data: report.data, answered: true, actions: [...surface.actions, action].slice(-MAX_PENDING_ACTIONS)});
    this.#wake(surface.id);
    this.#emitStatus(surface.id);
    return {...this.status(surface.id), waiting: wasWaiting};
  }

  /** The uncollected actions, waiting up to `timeoutMs` for the first one. Returning them collects them. */
  async takeActions(id: string, timeoutMs: number, signal?: AbortSignal): Promise<UserAction[]> {
    if (!this.get(id).actions.length && timeoutMs > 0) await this.#wait(id, timeoutMs, signal);
    const surface = this.get(id);
    // A caller that went away would never see the actions: leave them for the next call.
    if (signal?.aborted || !surface.actions.length) return [];
    await this.#save({...surface, actions: []});
    this.#emitStatus(id);
    return surface.actions;
  }

  status(id: string): SurfaceStatus {
    return {
      id,
      waiting: (this.#waiters.get(id)?.size ?? 0) > 0,
      pending: this.#surfaces.get(id)?.actions.length ?? 0,
      answered: this.#surfaces.get(id)?.answered ?? false,
    };
  }

  snapshot(): ServerEvents['snapshot'] {
    return {
      surfaces: this.list().map(surface => ({
        surface: summary(surface),
        messages: createMessages(surface),
        status: this.status(surface.id),
      })),
    };
  }

  subscribe(listener: Listener): () => void {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  #wait(id: string, timeoutMs: number, signal?: AbortSignal): Promise<void> {
    return new Promise(resolve => {
      const waiters = this.#waiters.get(id) ?? new Set();
      this.#waiters.set(id, waiters);
      const done = () => {
        clearTimeout(timer);
        signal?.removeEventListener('abort', done);
        waiters.delete(done);
        if (this.#surfaces.has(id)) this.#emitStatus(id);
        resolve();
      };
      const timer = setTimeout(done, timeoutMs);
      signal?.addEventListener('abort', done, {once: true});
      waiters.add(done);
      this.#emitStatus(id);
    });
  }

  #wake(id: string): void {
    for (const done of [...(this.#waiters.get(id) ?? [])]) done();
  }

  #emitStatus(id: string): void {
    this.#emit('status', this.status(id));
  }

  #emit: Listener = (name, payload) => {
    for (const listener of this.#listeners) listener(name, payload);
  };

  #file(id: string): string {
    return join(this.#folder, `${id}.json`);
  }

  /** Memory first, so readers never see an older surface than the page does; then the file, atomically. */
  #save(surface: Surface): Promise<void> {
    this.#surfaces.set(surface.id, surface);
    return this.#enqueue(async () => {
      const partial = `${this.#file(surface.id)}.partial`;
      await writeFile(partial, JSON.stringify(surface));
      await rename(partial, this.#file(surface.id));
    });
  }

  #enqueue(write: () => Promise<void>): Promise<void> {
    const result = this.#writes.then(write);
    this.#writes = result.catch(() => undefined);
    return result;
  }
}
