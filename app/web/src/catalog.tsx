/** The page's catalog: A2UI's basic components plus React implementations of ours. */
import {createComponentImplementation, type ReactCatalogComponent} from '@a2ui/react';
import type {Catalog} from '@a2ui/web_core';
import {basicCatalog} from '@a2ui/web_core/catalogs/basic/v1';
import type {CSSProperties, ReactNode} from 'react';
import {BadgeApi, CATALOG_ID, ChartApi, GridApi, MeterApi, StatApi, TableApi, type ToneName} from '../../shared/components.ts';
import {Chart} from './Chart.tsx';
import {DataTable} from './DataTable.tsx';
import {asRows, formatValue} from './format.ts';

// Status is never color alone: each tone has a mark too.
const TONE_MARKS: Record<ToneName, string> = {neutral: '', good: '✓', warning: '!', critical: '✕'};

function ToneMark({tone = 'neutral'}: {tone?: ToneName}) {
  return tone === 'neutral' ? null : (
    <span className={`tone-mark tone-${tone}`} role="img" aria-label={tone}>
      {TONE_MARKS[tone]}
    </span>
  );
}

/** Our hosts are `display: contents`, so this element is the flex item that `weight` applies to. */
function Item({weight, className, style, children}: {weight?: number; className?: string; style?: CSSProperties; children: ReactNode}) {
  const flex = weight === undefined ? undefined : `${weight} 1 0`;
  return (
    <div className={`item ${className ?? ''}`} style={{...style, flex}}>
      {children}
    </div>
  );
}

type ChildRef = string | {id: string; basePath?: string};

const Grid = createComponentImplementation(GridApi, ({props, buildChild}) => {
  const children = (Array.isArray(props.children) ? props.children : []) as ChildRef[];
  return (
    <Item weight={props.weight} className="grid" style={{'--min': `${props.minWidth ?? 240}px`} as CSSProperties}>
      {children.map((child, index) => {
        const {id, basePath} = typeof child === 'string' ? {id: child, basePath: undefined} : child;
        return (
          <div className="cell" key={`${id}:${basePath ?? index}`}>
            {buildChild(id, basePath)}
          </div>
        );
      })}
    </Item>
  );
});

const Stat = createComponentImplementation(StatApi, ({props}) => (
  <Item weight={props.weight} className="card stat">
    <span className="stat-label">{props.label}</span>
    <strong>{formatValue(props.value, props.format)}</strong>
    {(props.delta || (props.tone && props.tone !== 'neutral')) && (
      <span className="stat-delta">
        <ToneMark tone={props.tone} />
        {props.delta}
      </span>
    )}
  </Item>
));

const ChartComponent = createComponentImplementation(ChartApi, ({props}) => (
  <Item weight={props.weight}>
    <Chart
      kind={props.kind}
      title={props.title ?? ''}
      rows={asRows(props.data)}
      x={props.x}
      series={props.series}
      format={props.format}
      height={props.height}
    />
  </Item>
));

const Table = createComponentImplementation(TableApi, ({props}) => {
  const {rowKey} = props;
  const setSelected = (props as {setSelected?: (value: string[]) => void}).setSelected;
  const selected = Array.isArray(props.selected) ? props.selected.map(String) : [];
  const selection = rowKey && setSelected && 'selected' in props ? {rowKey, selected, onChange: setSelected} : undefined;
  return (
    <Item weight={props.weight} className="card">
      {props.title && (
        <div className="card-head">
          <h3>{props.title}</h3>
          {selection && <span className="muted">{selected.length} selected</span>}
        </div>
      )}
      <DataTable rows={asRows(props.rows)} columns={props.columns} selection={selection} />
    </Item>
  );
});

const Badge = createComponentImplementation(BadgeApi, ({props}) => (
  <span className="badge">
    <ToneMark tone={props.tone} />
    {props.text}
  </span>
));

const Meter = createComponentImplementation(MeterApi, ({props}) => {
  const max = props.max ?? 100;
  const value = Number(props.value) || 0;
  const share = Math.min(1, Math.max(0, value / max));
  return (
    <Item weight={props.weight} className="meter">
      <div className="meter-head">
        <span>
          <ToneMark tone={props.tone} /> {props.label}
        </span>
        <span className="num">{formatValue(share, 'percent')}</span>
      </div>
      <div className="meter-track" role="meter" aria-label={props.label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}>
        <div className={`meter-fill tone-${props.tone ?? 'neutral'}`} style={{width: `${share * 100}%`}} />
      </div>
    </Item>
  );
});

export const pageCatalog = (basicCatalog as unknown as Catalog<ReactCatalogComponent>).derive({
  catalogId: CATALOG_ID,
  components: [...basicCatalog.components.keys(), Grid, Stat, ChartComponent, Table, Badge, Meter],
});
