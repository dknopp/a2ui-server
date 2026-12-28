/** The sidebar's edge: drag it, or focus it and use the arrow keys. Double-click resets the width. */
import {clampWidth, DEFAULT_WIDTH, MAX_WIDTH, MIN_WIDTH} from './sidebar.ts';

const KEY_STEP = 16;

export function ResizeHandle({width, onResize}: {width: number; onResize: (width: number) => void}) {
  const keys: Record<string, number> = {
    ArrowLeft: width - KEY_STEP,
    ArrowRight: width + KEY_STEP,
    Home: MIN_WIDTH,
    End: MAX_WIDTH,
  };
  return (
    <div
      className="resize-handle no-print"
      role="separator"
      aria-label="Sidebar width"
      aria-orientation="vertical"
      aria-valuenow={width}
      aria-valuemin={MIN_WIDTH}
      aria-valuemax={MAX_WIDTH}
      tabIndex={0}
      title="Drag to resize, double-click to reset"
      onPointerDown={event => {
        event.preventDefault(); // no text selection while dragging
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event => {
        if (event.currentTarget.hasPointerCapture(event.pointerId)) onResize(clampWidth(event.clientX));
      }}
      onDoubleClick={() => onResize(DEFAULT_WIDTH)}
      onKeyDown={event => {
        const next = keys[event.key];
        if (next === undefined) return;
        event.preventDefault();
        onResize(clampWidth(next));
      }}
    />
  );
}
