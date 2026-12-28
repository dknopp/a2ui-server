import type {ValueFormat} from '../../shared/components.ts';

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

function currency(code: string): Intl.NumberFormatOptions {
  return {style: 'currency', currency: code, maximumFractionDigits: 2, trailingZeroDisplay: 'stripIfInteger'} as never;
}

const NUMBER_FORMATS: Partial<Record<ValueFormat, Intl.NumberFormatOptions>> = {
  number: {maximumFractionDigits: 2},
  compact: {notation: 'compact', maximumFractionDigits: 1},
  percent: {style: 'percent', maximumFractionDigits: 1},
  usd: currency('USD'),
  eur: currency('EUR'),
  gbp: currency('GBP'),
};

function formatDate(value: string | number, withTime: boolean): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: withTime ? 'short' : undefined,
    // "2026-03-01" parses as midnight UTC; showing it in local time could give the day before.
    timeZone: typeof value === 'string' && DATE_ONLY.test(value) ? 'UTC' : undefined,
  }).format(date);
}

/** Text for a value. Without a format, numbers get separators and everything else is shown as it is. */
export function formatValue(value: unknown, format?: ValueFormat): string {
  if (value === null || value === undefined || value === '') return '–';
  if ((format === 'date' || format === 'datetime') && (typeof value === 'string' || typeof value === 'number')) {
    return formatDate(value, format === 'datetime');
  }
  if (typeof value === 'number' && format !== 'text') {
    return new Intl.NumberFormat(undefined, NUMBER_FORMATS[format ?? 'number']).format(value);
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

export type Row = Record<string, unknown>;

/** The bound value as rows; anything that isn't a list of objects counts as empty. */
export function asRows(value: unknown): Row[] {
  return Array.isArray(value) ? value.filter((row): row is Row => typeof row === 'object' && row !== null) : [];
}
