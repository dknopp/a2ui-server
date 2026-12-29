import {useState} from 'react';
import type {BoardLane} from '../../shared/components.ts';
import type {Row} from './format.ts';
import {fillLanes, type BoardCard, type CardLink, type FilledLane} from './lanes.ts';
import {ToneMark} from './ToneMark.tsx';

const FIRST_CARDS = 5;

function CardLinkView({label, href}: CardLink) {
  if (!href) return <span className="muted">{label}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {label}
    </a>
  );
}

function CardView({card}: {card: BoardCard}) {
  const {key, title, summary, tag, links} = card;
  return (
    <li className="board-card">
      {(key || tag) && (
        <div className="board-card-head">
          <span className="muted">{key}</span>
          {tag && <span className="badge">{tag}</span>}
        </div>
      )}
      <strong>{title || key || 'Untitled'}</strong>
      {summary && <p>{summary}</p>}
      {links.length > 0 && (
        <div className="board-links">
          {links.map((link, index) => (
            <CardLinkView key={index} {...link} />
          ))}
        </div>
      )}
    </li>
  );
}

function LaneView({lane: {label, tone = 'neutral', folded = false}, cards}: FilledLane) {
  const [all, setAll] = useState(false);
  const hidden = cards.length - FIRST_CARDS;
  // <details> rather than a button: it still opens while the surface is locked after an answer.
  return (
    <details className={`board-lane edge-${tone}`} open={!folded}>
      <summary>
        <ToneMark tone={tone} />
        <span className="board-lane-label">{label}</span>
        <span className="muted num">{cards.length}</span>
      </summary>
      {cards.length === 0 && <p className="board-empty muted">Nothing here</p>}
      <ul>
        {(all ? cards : cards.slice(0, FIRST_CARDS)).map(card => (
          <CardView key={card.index} card={card} />
        ))}
      </ul>
      {hidden > 0 && (
        <button type="button" className="quiet" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `${hidden} more`}
        </button>
      )}
    </details>
  );
}

export function Board({lanes, items}: {lanes: BoardLane[]; items: Row[]}) {
  return (
    <div className="board">
      {fillLanes(lanes, items).map(lane => (
        <LaneView key={lane.id} {...lane} />
      ))}
    </div>
  );
}
