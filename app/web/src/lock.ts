/** When a surface stops taking answers. */
import type {SurfaceView} from './canvas.ts';

/** True while an answer is on its way or with Claude, so it can't be sent twice by accident. */
export function isLocked({sent, status}: Pick<SurfaceView, 'sent' | 'status'>): boolean {
  if (sent === 'failed' || sent === 'again') return false;
  return sent !== undefined || status.answered;
}
