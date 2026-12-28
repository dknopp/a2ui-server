/** How the user likes the sidebar: how wide, and whether it shows. Remembered by this browser. */
import {useState} from 'react';

export const DEFAULT_WIDTH = 232;
export const MIN_WIDTH = 180;
export const MAX_WIDTH = 560;
const STORAGE_KEY = 'a2ui-sidebar';

export interface SidebarLayout {
  width: number;
  hidden: boolean;
}

export const clampWidth = (width: number): number => Math.round(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, width)));

/** The layout in a stored string; the default for anything missing or unreadable. */
export function parseLayout(stored: string | null): SidebarLayout {
  let layout: Partial<SidebarLayout> | null = null;
  try {
    layout = JSON.parse(stored ?? 'null') as Partial<SidebarLayout> | null;
  } catch {
    // Not ours, or damaged.
  }
  const width = typeof layout?.width === 'number' ? clampWidth(layout.width) : DEFAULT_WIDTH;
  return {width, hidden: layout?.hidden === true};
}

export function useSidebarLayout(): [SidebarLayout, (change: Partial<SidebarLayout>) => void] {
  const [layout, setLayout] = useState(() => parseLayout(localStorage.getItem(STORAGE_KEY)));
  const change = (part: Partial<SidebarLayout>) => {
    const next = {...layout, ...part};
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    setLayout(next);
  };
  return [layout, change];
}
