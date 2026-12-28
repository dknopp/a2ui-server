/** Building and changing surfaces. Pure functions: each returns a new surface or throws a readable error. */
import {MessageProcessor, STRICT_VALIDATION} from '@a2ui/web_core';
import {getComponentReferences} from '@a2ui/web_core/v1_0';
import {CATALOG_ID} from '../shared/components.ts';
import type {A2uiMessage, SurfaceSummary} from '../shared/protocol.ts';
import {catalog} from './catalog.ts';

export type Component = {id: string; component: string} & Record<string, unknown>;
export type Data = Record<string, unknown>;
export interface DataPatch {
  path: string;
  value: unknown;
}

export interface UserAction {
  name: string;
  component: string;
  context: Record<string, unknown>;
  data: Data;
  at: string;
}

export interface Surface extends SurfaceSummary {
  components: Component[];
  data: Data;
  /** The user chose the title, so rendering the surface again keeps it. */
  titleByUser?: boolean;
  pinnedAt?: string;
  /** The user sent an action and Claude hasn't changed what the surface shows since. */
  answered?: boolean;
  /** Actions Claude has not collected yet, oldest first. */
  actions: UserAction[];
}

const SURFACE_ID = /^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$/;

/** The messages that draw a surface from nothing. */
export function createMessages(surface: Pick<Surface, 'id' | 'components' | 'data'>): A2uiMessage[] {
  return [
    {
      version: '1.0',
      createSurface: {
        surfaceId: surface.id,
        catalogId: CATALOG_ID,
        sendDataModel: true,
        components: surface.components,
        dataModel: surface.data,
      },
    } as A2uiMessage,
  ];
}

export function patchMessages(id: string, patches: DataPatch[]): A2uiMessage[] {
  return patches.map(({path, value}) => ({version: '1.0', updateDataModel: {surfaceId: id, path, value}}));
}

/** Run messages through the same processor the page uses, strictly; return the resulting data. */
function validate(id: string, messages: A2uiMessage[]): Data {
  const processor = new MessageProcessor([catalog] as never, undefined, {
    version: '1.0',
    validationConfig: STRICT_VALIDATION,
  });
  try {
    processor.processMessages(messages as never);
    return structuredClone(processor.model.surfacesMap.get(id)!.dataModel.get('/') ?? {}) as Data;
  } finally {
    processor.dispose();
  }
}

export function buildSurface(input: {
  id: string;
  title: string;
  components: Component[];
  data: Data;
  previousRevision?: number;
}): Surface {
  if (!SURFACE_ID.test(input.id)) {
    throw new Error(`Invalid surface_id "${input.id}": use lowercase letters, digits and hyphens, up to 64 characters`);
  }
  const duplicate = input.components.find((item, index) => input.components.findIndex(c => c.id === item.id) !== index);
  if (duplicate) throw new Error(`Component id "${duplicate.id}" is used twice`);
  const data = validate(input.id, createMessages(input));
  return {
    id: input.id,
    title: input.title,
    components: input.components,
    data,
    actions: [],
    revision: (input.previousRevision ?? 0) + 1,
    updatedAt: new Date().toISOString(),
  };
}

function reachableIds(components: Map<string, Component>): Set<string> {
  const seen = new Set<string>();
  const queue = ['root'];
  while (queue.length) {
    const id = queue.pop()!;
    const component = components.get(id);
    if (!component || seen.has(id)) continue;
    seen.add(id);
    for (const [child] of getComponentReferences(component, catalog as never)) queue.push(child);
  }
  return seen;
}

/** Add or replace components by id, then apply data patches. Components that end up unused are dropped. */
export function updateSurface(
  surface: Surface,
  change: {title?: string; components?: Component[]; patches?: DataPatch[]},
): Surface {
  const sent = change.components ?? [];
  const merged = new Map(surface.components.map(component => [component.id, component]));
  for (const component of sent) merged.set(component.id, component);
  if (sent.length) {
    const reachable = reachableIds(merged);
    const sentIds = new Set(sent.map(component => component.id));
    // A component Claude just sent but never attached is a mistake, so it stays and fails validation.
    for (const id of merged.keys()) if (!reachable.has(id) && !sentIds.has(id)) merged.delete(id);
  }
  const components = [...merged.values()];
  const draft = {id: surface.id, components, data: surface.data};
  const data = validate(surface.id, [...createMessages(draft), ...patchMessages(surface.id, change.patches ?? [])]);
  return {
    ...surface,
    title: change.title ?? surface.title,
    answered: change.components?.length || change.patches?.length ? false : surface.answered,
    titleByUser: change.title === undefined ? surface.titleByUser : false,
    components,
    data,
    revision: surface.revision + 1,
    updatedAt: new Date().toISOString(),
  };
}

function hasPath(data: Data, pointer: string): boolean {
  let current: unknown = data;
  for (const raw of pointer.split('/').slice(1).filter(Boolean)) {
    const key = raw.replaceAll('~1', '/').replaceAll('~0', '~');
    if (typeof current !== 'object' || current === null || !Object.hasOwn(current, key)) return false;
    current = (current as Data)[key];
  }
  return true;
}

/** Absolute bindings that match nothing in the data. They render blank, so Claude should hear about them. */
export function missingBindings(surface: Pick<Surface, 'components' | 'data'>): string[] {
  const missing = new Set<string>();
  const visit = (value: unknown, owner: string): void => {
    if (Array.isArray(value)) return value.forEach(item => visit(item, owner));
    if (typeof value !== 'object' || value === null) return;
    const record = value as Data;
    const path = record['@path'] ?? (typeof record.componentId === 'string' ? record.path : undefined);
    if (typeof path === 'string' && path.startsWith('/') && !hasPath(surface.data, path)) {
      missing.add(`${owner}: ${path}`);
    }
    Object.values(record).forEach(item => visit(item, owner));
  };
  for (const component of surface.components) visit(component, component.id);
  return [...missing];
}

export function summary({id, title, revision, updatedAt, pinnedAt}: Surface): SurfaceSummary {
  return {id, title, revision, updatedAt, pinnedAt};
}
