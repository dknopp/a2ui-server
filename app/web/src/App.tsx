import {A2uiSurface, MarkdownContext} from '@a2ui/react';
import {renderMarkdown} from '@a2ui/markdown-it';
import {useSyncExternalStore} from 'react';
import {SurfaceList} from './SurfaceList.tsx';
import type {Canvas, SurfaceView} from './canvas.ts';
import {isLocked} from './lock.ts';

/** Says what became of the user's answer, next to wherever they are on the page. */
function Delivery({view, onAgain}: {view: SurfaceView; onAgain: () => void}) {
  const {sent, status} = view;
  if (sent === 'sending') return <p className="delivery">Sending…</p>;
  if (sent === 'failed') {
    return <p className="delivery failed">Not sent: the canvas server didn’t accept it. Your answers are still here, so try again.</p>;
  }
  if (!isLocked(view)) return null;
  const uncollected = status.pending > 0 && sent !== 'delivered';
  return (
    <div className="delivery sent">
      <span className="tick" aria-hidden="true">
        check_circle
      </span>
      <p>
        <strong>Answer sent.</strong>{' '}
        {uncollected ? 'Claude isn’t waiting right now, so tell it to check this page.' : 'Claude has it.'}
      </p>
      <button type="button" className="quiet" onClick={onAgain}>
        Change answer
      </button>
    </div>
  );
}

function SurfacePane({view, canvas}: {view: SurfaceView; canvas: Canvas}) {
  const {summary, model, error, status} = view;
  const locked = isLocked(view);
  return (
    <main>
      <header className="page-head">
        <h1>{summary.title}</h1>
        <p className="note">{status.waiting && !locked && 'Claude is waiting for you.'}</p>
      </header>
      {error && <p className="problem">This surface couldn’t be drawn: {error}</p>}
      {model && (
        <fieldset
          className="surface"
          disabled={locked}
          onInput={() => canvas.markEdited(summary.id)}
          onChange={() => canvas.markEdited(summary.id)}
        >
          <A2uiSurface key={summary.id} surface={model} />
        </fieldset>
      )}
      <div role="status" className="delivery-area no-print">
        <Delivery view={view} onAgain={() => canvas.answerAgain(summary.id)} />
      </div>
    </main>
  );
}

export function App({canvas}: {canvas: Canvas}) {
  const {connected, loaded, selected, surfaces} = useSyncExternalStore(canvas.subscribe, canvas.getState);
  const current = surfaces.find(({summary}) => summary.id === selected) ?? (selected ? undefined : surfaces[0]);

  return (
    <MarkdownContext.Provider value={renderMarkdown}>
      <div className="shell">
        <nav aria-label="Surfaces" className="no-print">
          <SurfaceList surfaces={surfaces} currentId={current?.summary.id} canvas={canvas} />
          {loaded && !connected && <p className="problem">Disconnected from the server. Reconnecting…</p>}
        </nav>
        {current ? (
          <SurfacePane view={current} canvas={canvas} />
        ) : (
          <main className="blank">
            {loaded ? (
              <>
                <h1>{selected ? 'That surface is gone' : 'Nothing here yet'}</h1>
                <p>{selected ? 'It was deleted. Pick another one, or ask Claude for a new one.' : 'Ask Claude to show you something, such as a dashboard of your open pull requests.'}</p>
              </>
            ) : (
              <p>Connecting…</p>
            )}
          </main>
        )}
      </div>
    </MarkdownContext.Provider>
  );
}
