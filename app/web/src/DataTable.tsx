import {useMemo, useState} from 'react';
import type {ValueFormat} from '../../shared/components.ts';
import {formatValue, type Row} from './format.ts';

export interface Column {
  key: string;
  label?: string;
  format?: ValueFormat;
  align?: 'start' | 'end';
}

export interface Selection {
  rowKey: string;
  selected: string[];
  onChange: (selected: string[]) => void;
}

function compare(a: unknown, b: unknown): number {
  const missing = Number(a === null || a === undefined) - Number(b === null || b === undefined);
  if (missing) return missing;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), undefined, {numeric: true});
}

export function DataTable({rows, columns, selection}: {rows: Row[]; columns: Column[]; selection?: Selection}) {
  const [sort, setSort] = useState<{key: string; descending: boolean}>();
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const direction = sort.descending ? -1 : 1;
    return [...rows].sort((a, b) => direction * compare(a[sort.key], b[sort.key]));
  }, [rows, sort]);
  const numeric = new Set(columns.filter(({key}) => rows.some(row => typeof row[key] === 'number')).map(({key}) => key));
  const alignOf = ({key, align}: Column) => align ?? (numeric.has(key) ? 'end' : 'start');

  const ids = selection ? rows.map(row => String(row[selection.rowKey])) : [];
  const allTicked = ids.length > 0 && ids.every(id => selection!.selected.includes(id));
  const toggle = (id: string) => {
    const {selected, onChange} = selection!;
    onChange(selected.includes(id) ? selected.filter(other => other !== id) : [...selected, id]);
  };

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {selection && (
              <th className="tick">
                <input
                  type="checkbox"
                  aria-label="Select all rows"
                  checked={allTicked}
                  onChange={() => selection.onChange(allTicked ? [] : ids)}
                />
              </th>
            )}
            {columns.map(column => {
              const active = sort?.key === column.key;
              return (
                <th
                  key={column.key}
                  style={{textAlign: alignOf(column)}}
                  aria-sort={active ? (sort.descending ? 'descending' : 'ascending') : 'none'}
                >
                  <button
                    type="button"
                    onClick={() => setSort({key: column.key, descending: active && !sort.descending})}
                  >
                    {column.label ?? column.key}
                    <span aria-hidden="true">{active ? (sort.descending ? ' ↓' : ' ↑') : ''}</span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, index) => {
            const id = selection && String(row[selection.rowKey]);
            return (
              <tr key={id ?? index}>
                {id !== undefined && (
                  <td className="tick">
                    <input
                      type="checkbox"
                      aria-label={`Select ${formatValue(row[columns[0]!.key])}`}
                      checked={selection!.selected.includes(id)}
                      onChange={() => toggle(id)}
                    />
                  </td>
                )}
                {columns.map(column => (
                  <td key={column.key} style={{textAlign: alignOf(column)}} className={numeric.has(column.key) ? 'num' : undefined}>
                    {formatValue(row[column.key], column.format)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      {rows.length === 0 && <p className="empty">No rows</p>}
    </div>
  );
}
