/** The page's state: surfaces from the event stream, and actions sent back. Lives outside React. */
import type {ReactCatalogComponent} from '@a2ui/react';
import {MessageProcessor, type SurfaceModel} from '@a2ui/web_core';
import {byListOrder} from '../../shared/protocol.ts';
import type {ActionReport, A2uiMessage, ServerEvents, SurfaceStatus, SurfaceSummary} from '../../shared/protocol.ts';
import {pageCatalog} from './catalog.tsx';
import {replaceOnChange} from './dataModel.ts';
import {isLocked} from './lock.ts';

export interface SurfaceView {
  summary: SurfaceSummary;
  status: SurfaceStatus;
  /** Undefined if the page could not draw it; `error` says why. */
  model?: SurfaceModel<ReactCatalogComponent>;
  error?: string;
  /** What happened to the last action sent from this page; 'again' if the user chose to change their answer. */
  sent?: 'sending' | 'delivered' | 'queued' | 'failed' | 'again';
}

export interface CanvasState {
  connected: boolean;
  loaded: boolean;
  selected?: string;
  surfaces: SurfaceView[];
}

const selectedFromUrl = () => decodeURIComponent(location.hash.replace(/^#\/?/, '')) || undefined;

export class Canvas {
  #state: CanvasState = {connected: false, loaded: false, selected: selectedFromUrl(), surfaces: []};
  readonly #listeners = new Set<() => void>();
  /** Surfaces with edits the user has not submitted; a new surface must not take the page away from them. */
  readonly #edited = new Set<string>();
  readonly #processor = new MessageProcessor<ReactCatalogComponent>([pageCatalog], action => void this.#sendAction(action));

  constructor() {
    this.#processor.model.onSurfaceCreated.subscribe(({dataModel}) => void replaceOnChange(dataModel));
  }

  start(): () => void {
    const events = new EventSource('/api/events');
    const on = <Name extends keyof ServerEvents>(name: Name, handle: (payload: ServerEvents[Name]) => void) =>
      events.addEventListener(name, event => handle(JSON.parse((event as MessageEvent<string>).data)));
    on('snapshot', payload => this.#applySnapshot(payload));
    on('surface', payload => this.#applySurface(payload));
    on('status', status => this.#patch(status.id, {status}));
    on('deleted', ({id}) => this.#remove(id));
    on('show', ({id}) => this.#goTo(id));
    events.onerror = () => this.#set({connected: false});
    const onHash = () => this.#set({selected: selectedFromUrl()});
    addEventListener('hashchange', onHash);
    return () => {
      events.close();
      removeEventListener('hashchange', onHash);
    };
  }

  subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  getState = (): CanvasState => this.#state;

  markEdited(id: string): void {
    this.#edited.add(id);
  }

  answerAgain(id: string): void {
    this.#patch(id, {sent: 'again'});
  }

  async delete(id: string): Promise<void> {
    await fetch(`/api/surfaces/${id}`, {method: 'DELETE'});
  }

  /** Rename or pin a surface; false if the server didn't take it. */
  async change(id: string, change: {title: string} | {pinned: boolean}): Promise<boolean> {
    const request = {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(change)};
    return fetch(`/api/surfaces/${id}`, request).then(
      response => response.ok,
      () => false,
    );
  }

  #applySnapshot({surfaces}: ServerEvents['snapshot']): void {
    const kept = new Set(surfaces.map(({surface}) => surface.id));
    for (const {summary} of this.#state.surfaces) if (!kept.has(summary.id)) this.#remove(summary.id);
    for (const {surface, messages, status} of surfaces) {
      // After a reconnect, a surface that hasn't changed keeps whatever the user has typed into it.
      if (this.#find(surface.id)?.summary.revision !== surface.revision) this.#draw(surface, messages, true);
      this.#patch(surface.id, {status});
    }
    this.#set({connected: true, loaded: true});
  }

  #applySurface({surface, messages, replaced}: ServerEvents['surface']): void {
    const known = this.#find(surface.id);
    if (known && known.summary.revision >= surface.revision) return;
    this.#draw(surface, messages, replaced);
    if (replaced) this.#goTo(surface.id);
  }

  /** Show another surface, unless the user is in the middle of filling in this one. */
  #goTo(id: string): void {
    const current = this.#state.selected;
    if (id !== current && !(current && this.#edited.has(current))) location.hash = `/${id}`;
  }

  #draw(summary: SurfaceSummary, messages: A2uiMessage[], replace: boolean): void {
    const {surfacesMap} = this.#processor.model;
    let error: string | undefined;
    try {
      if (replace && surfacesMap.has(summary.id)) {
        this.#processor.processMessages([{version: '1.0', deleteSurface: {surfaceId: summary.id}}]);
      }
      if (replace) this.#edited.delete(summary.id);
      this.#processor.processMessages(messages);
    } catch (cause) {
      error = (cause as Error).message;
      console.error(cause);
    }
    const known = this.#find(summary.id);
    const view: SurfaceView = {
      status: known?.status ?? {id: summary.id, waiting: false, pending: 0, answered: false},
      sent: replace || messages.length ? undefined : known?.sent,
      summary,
      error,
      model: surfacesMap.get(summary.id),
    };
    const others = this.#state.surfaces.filter(other => other.summary.id !== summary.id);
    this.#set({surfaces: [...others, view].sort((a, b) => byListOrder(a.summary, b.summary))});
  }

  async #sendAction(action: {surfaceId: string; name: string; sourceComponentId: string; context: Record<string, unknown>}) {
    const {surfaceId, name, sourceComponentId, context} = action;
    const before = this.#find(surfaceId);
    if (!before || isLocked(before)) return;
    const data = (this.#processor.model.surfacesMap.get(surfaceId)?.dataModel.get('/') ?? {}) as Record<string, unknown>;
    const report: ActionReport = {surfaceId, name, sourceComponentId, context, data};
    this.#patch(surfaceId, {sent: 'sending'});
    try {
      const response = await fetch('/api/actions', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(report),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const {waiting} = (await response.json()) as SurfaceStatus;
      this.#edited.delete(surfaceId);
      // Claude may already have changed the surface in reply, which unlocked it.
      const replied = this.#find(surfaceId)?.summary.revision !== before.summary.revision;
      this.#patch(surfaceId, {sent: replied ? undefined : waiting ? 'delivered' : 'queued'});
    } catch (error) {
      console.error(error);
      this.#patch(surfaceId, {sent: 'failed'});
    }
  }

  #remove(id: string): void {
    this.#processor.processMessages([{version: '1.0', deleteSurface: {surfaceId: id}}]);
    this.#edited.delete(id);
    this.#set({surfaces: this.#state.surfaces.filter(({summary}) => summary.id !== id)});
  }

  #find(id: string): SurfaceView | undefined {
    return this.#state.surfaces.find(({summary}) => summary.id === id);
  }

  #patch(id: string, change: Partial<SurfaceView>): void {
    this.#set({surfaces: this.#state.surfaces.map(view => (view.summary.id === id ? {...view, ...change} : view))});
  }

  #set(change: Partial<CanvasState>): void {
    this.#state = {...this.#state, ...change};
    for (const listener of this.#listeners) listener();
  }
}
