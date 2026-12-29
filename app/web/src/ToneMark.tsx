import type {ToneName} from '../../shared/components.ts';

// Status is never color alone: each tone has a mark too.
const TONE_MARKS: Record<ToneName, string> = {neutral: '', active: '▸', good: '✓', warning: '!', critical: '✕'};

export function ToneMark({tone = 'neutral'}: {tone?: ToneName}) {
  return tone === 'neutral' ? null : (
    <span className={`tone-mark tone-${tone}`} role="img" aria-label={tone}>
      {TONE_MARKS[tone]}
    </span>
  );
}
