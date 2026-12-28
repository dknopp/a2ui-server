/** What the server and the page say to each other, around the A2UI messages themselves. */
import type {AgentToRendererMessage} from '@a2ui/web_core/v1_0';

export const MAX_TITLE_LENGTH = 120;

export type A2uiMessage = AgentToRendererMessage;

export interface SurfaceSummary {
  id: string;
  title: string;
  /** Grows with every change Claude makes; the page skips snapshots it already has. */
  revision: number;
  updatedAt: string;
}

export interface SurfaceStatus {
  id: string;
  /** Claude is waiting for an action from this surface right now. */
  waiting: boolean;
  /** Actions Claude has not collected yet. */
  pending: number;
  /** The user has answered and Claude hasn't changed the surface since, so the page keeps it locked. */
  answered: boolean;
}

/** Events on /api/events, by SSE event name. */
export interface ServerEvents {
  snapshot: {surfaces: Array<{surface: SurfaceSummary; messages: A2uiMessage[]; status: SurfaceStatus}>};
  /** `replaced` is true when the surface was rendered anew rather than updated in place. */
  surface: {surface: SurfaceSummary; messages: A2uiMessage[]; replaced: boolean};
  status: SurfaceStatus;
  deleted: {id: string};
  /** Claude wants the user to look at this surface. */
  show: {id: string};
}

/** Body of POST /api/actions. */
export interface ActionReport {
  surfaceId: string;
  name: string;
  sourceComponentId: string;
  context: Record<string, unknown>;
  /** The surface's data as the user left it, including fields the action did not name. */
  data: Record<string, unknown>;
}
