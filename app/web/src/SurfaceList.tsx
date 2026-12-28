/** The sidebar: find, open, pin, rename and delete surfaces. */
import {useRef, useState} from 'react';
import {MAX_TITLE_LENGTH, type SurfaceSummary} from '../../shared/protocol.ts';
import type {Canvas, SurfaceView} from './canvas.ts';
import {matchesSearch} from './search.ts';

const TIME = new Intl.DateTimeFormat(undefined, {dateStyle: 'medium', timeStyle: 'short'});

function RenameField({summary, onDone}: {summary: SurfaceSummary; onDone: (title?: string) => void}) {
  const cancelled = useRef(false);
  return (
    <input
      className="rename"
      aria-label={`New name for ${summary.title}`}
      defaultValue={summary.title}
      maxLength={MAX_TITLE_LENGTH}
      autoFocus
      onFocus={event => event.currentTarget.select()}
      onKeyDown={event => {
        if (event.nativeEvent.isComposing) return;
        if (event.key === 'Escape') cancelled.current = true;
        // Leaving the field is what saves, so Enter, Escape and clicking away all end up in onBlur.
        if (event.key === 'Escape' || event.key === 'Enter') event.currentTarget.blur();
      }}
      onBlur={event => {
        const title = event.currentTarget.value.trim();
        onDone(cancelled.current || !title || title === summary.title ? undefined : title);
      }}
    />
  );
}

export function SurfaceList({surfaces, currentId, canvas}: {surfaces: SurfaceView[]; currentId?: string; canvas: Canvas}) {
  const [query, setQuery] = useState('');
  const [renaming, setRenaming] = useState<string>();
  const [problem, setProblem] = useState<string>();
  const found = surfaces.filter(({summary}) => matchesSearch(summary.title, query));

  const report = (saved: boolean, action: string, {title}: SurfaceSummary) =>
    setProblem(saved ? undefined : `Couldn’t ${action} “${title}”. Try again.`);

  const finishRename = async (summary: SurfaceSummary, title?: string) => {
    setRenaming(undefined);
    if (title !== undefined) report(await canvas.change(summary.id, {title}), 'rename', summary);
  };

  const togglePin = async (summary: SurfaceSummary) => {
    const pinned = !summary.pinnedAt;
    report(await canvas.change(summary.id, {pinned}), pinned ? 'pin' : 'unpin', summary);
  };

  return (
    <>
      {surfaces.length > 0 && (
        <input
          type="search"
          className="search"
          placeholder="Search by name"
          aria-label="Search surfaces by name"
          value={query}
          onChange={event => setQuery(event.currentTarget.value)}
        />
      )}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <ul>
        {found.map(({summary, status}) => (
          <li key={summary.id} aria-current={summary.id === currentId ? 'page' : undefined}>
            {renaming === summary.id ? (
              <RenameField summary={summary} onDone={title => void finishRename(summary, title)} />
            ) : (
              <>
                <a href={`#/${summary.id}`} title={summary.title}>
                  <span>{summary.title}</span>
                  <small>{status.waiting ? 'Waiting for you' : TIME.format(new Date(summary.updatedAt))}</small>
                </a>
                <button
                  type="button"
                  className="quiet icon"
                  title={summary.pinnedAt ? 'Unpin' : 'Pin to the top'}
                  aria-label={`Pin ${summary.title}`}
                  aria-pressed={summary.pinnedAt !== undefined}
                  onClick={() => void togglePin(summary)}
                >
                  push_pin
                </button>
                <button type="button" className="quiet icon" title="Rename" aria-label={`Rename ${summary.title}`} onClick={() => setRenaming(summary.id)}>
                  edit
                </button>
                <button
                  type="button"
                  className="quiet icon"
                  title="Delete"
                  aria-label={`Delete ${summary.title}`}
                  onClick={() => confirm(`Delete “${summary.title}”?`) && void canvas.delete(summary.id)}
                >
                  delete
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      {surfaces.length > 0 && found.length === 0 && <p className="muted no-match">No surface has that name</p>}
    </>
  );
}
