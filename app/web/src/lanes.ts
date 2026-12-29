/** Sorting a board's items into its lanes. Item values come from anywhere, so nothing here trusts their type. */
import type {BoardLane} from '../../shared/components.ts';
import type {Row} from './format.ts';

export interface CardLink {
  label: string;
  /** Missing when the address isn't a web page: the label is then shown as plain text. */
  href?: string;
}

export interface BoardCard {
  /** Where the item is in the data, which stays the same when it changes lanes. */
  index: number;
  key: string;
  title: string;
  summary: string;
  tag: string;
  links: CardLink[];
}

export interface FilledLane {
  id: string;
  lane: Omit<BoardLane, 'key'>;
  cards: BoardCard[];
}

function asText(value: unknown): string {
  return typeof value === 'string' || typeof value === 'number' ? String(value) : '';
}

function webAddress(value: unknown): string | undefined {
  const url = typeof value === 'string' ? URL.parse(value) : null;
  return url?.protocol === 'https:' || url?.protocol === 'http:' ? url.href : undefined;
}

function asLinks(value: unknown): CardLink[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap(link => {
    const href = webAddress(link?.url);
    const label = asText(link?.label) || href;
    return label ? [{label, href}] : [];
  });
}

/** The lanes in order with their cards. Items whose lane isn't on the board get a lane of their own at the end. */
export function fillLanes(lanes: BoardLane[], items: Row[]): FilledLane[] {
  const filled = lanes.map(({key, ...lane}): FilledLane => ({id: `lane:${key}`, lane, cards: []}));
  const other: FilledLane = {id: 'other', lane: {label: 'Other'}, cards: []};
  items.forEach((item, index) => {
    const position = lanes.findIndex(({key}) => key === item.lane);
    const card = {
      index,
      key: asText(item.key),
      title: asText(item.title),
      summary: asText(item.summary),
      tag: asText(item.tag),
      links: asLinks(item.links),
    };
    (filled[position] ?? other).cards.push(card);
  });
  return other.cards.length ? [...filled, other] : filled;
}
