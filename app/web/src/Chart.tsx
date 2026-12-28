import {useState} from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {ValueFormat} from '../../shared/components.ts';
import {formatValue, type Row} from './format.ts';
import {DataTable} from './DataTable.tsx';

export interface ChartProps {
  kind: 'line' | 'area' | 'bar' | 'stackedBar' | 'horizontalBar' | 'donut';
  title: string;
  rows: Row[];
  x: string;
  series: Array<{key: string; label?: string}>;
  format?: ValueFormat;
  height?: number;
}

const MAX_SLICES = 8;
const color = (index: number) => `var(--series-${index + 1})`;
const TICK = {fill: 'var(--ink-2)', fontSize: 12};
const AXIS_LINE = {stroke: 'var(--axis)'};

/** At most eight slices, so colors never repeat: the smallest ones fold into "Other". */
function toSlices(rows: Row[], x: string, key: string): Array<{name: string; value: number}> {
  const slices = rows.map(row => ({name: String(row[x]), value: Number(row[key]) || 0}));
  if (slices.length <= MAX_SLICES) return slices;
  const sorted = [...slices].sort((a, b) => b.value - a.value);
  const rest = sorted.slice(MAX_SLICES - 1).reduce((total, slice) => total + slice.value, 0);
  return [...sorted.slice(0, MAX_SLICES - 1), {name: 'Other', value: rest}];
}

function Plot({kind, rows, x, series, format}: ChartProps) {
  const show = (value: unknown) => formatValue(value, format);
  const axisFormat = format ?? (rows.some(row => series.some(({key}) => Math.abs(Number(row[key])) >= 10_000)) ? 'compact' : 'number');
  const tooltip = (
    <Tooltip
      cursor={kind === 'line' || kind === 'area' ? {stroke: 'var(--axis)'} : {fill: 'var(--hover)'}}
      content={({active, payload, label}) =>
        active && payload?.length ? (
          <div className="tooltip">
            {kind !== 'donut' && <div className="muted">{String(label)}</div>}
            {payload.map(item => (
              <div key={String(item.name)}>
                <i style={{background: item.payload?.fill ?? item.color}} />
                {item.name} <strong>{show(item.value)}</strong>
              </div>
            ))}
          </div>
        ) : null
      }
    />
  );
  const legend = <Legend itemSorter={null} iconType="circle" iconSize={8} formatter={name => <span className="legend-name">{name}</span>} />;

  if (kind === 'donut') {
    const slices = toSlices(rows, x, series[0]!.key);
    return (
      <PieChart>
        <Pie data={slices} dataKey="value" nameKey="name" startAngle={90} endAngle={-270} innerRadius="58%" outerRadius="88%" stroke="var(--card)" strokeWidth={2} isAnimationActive={false}>
          {slices.map((slice, index) => (
            <Cell key={slice.name} fill={color(index)} />
          ))}
        </Pie>
        {tooltip}
        {legend}
      </PieChart>
    );
  }

  const horizontal = kind === 'horizontalBar';
  const categoryAxis = {dataKey: x, tick: TICK, tickLine: false, axisLine: AXIS_LINE};
  const valueAxis = {
    tick: TICK,
    tickLine: false,
    axisLine: false,
    tickFormatter: (value: number) => formatValue(value, axisFormat),
  };
  const axes = horizontal ? (
    <>
      <CartesianGrid horizontal={false} stroke="var(--grid)" />
      <XAxis type="number" {...valueAxis} />
      <YAxis type="category" width="auto" {...categoryAxis} />
    </>
  ) : (
    <>
      <CartesianGrid vertical={false} stroke="var(--grid)" />
      <XAxis minTickGap={16} {...categoryAxis} />
      <YAxis width="auto" {...valueAxis} />
    </>
  );
  const shared = {data: rows, margin: {top: 8, right: 12, bottom: 0, left: 0}};
  const named = series.map(({key, label}, index) => ({dataKey: key, name: label ?? key, index}));
  const key = series.length > 1 ? legend : null;

  if (kind === 'line') {
    return (
      <LineChart {...shared}>
        {axes}
        {tooltip}
        {key}
        {named.map(({index, ...line}) => (
          <Line key={line.dataKey} {...line} stroke={color(index)} strokeWidth={2} dot={rows.length === 1} activeDot={{r: 4, stroke: 'var(--card)', strokeWidth: 2}} isAnimationActive={false} />
        ))}
      </LineChart>
    );
  }
  if (kind === 'area') {
    return (
      <AreaChart {...shared}>
        {axes}
        {tooltip}
        {key}
        {named.map(({index, ...area}) => (
          <Area key={area.dataKey} {...area} stroke={color(index)} strokeWidth={2} fill={color(index)} fillOpacity={0.1} isAnimationActive={false} />
        ))}
      </AreaChart>
    );
  }
  const stacked = kind === 'stackedBar';
  const rounded: [number, number, number, number] = horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0];
  return (
    <BarChart {...shared} layout={horizontal ? 'vertical' : 'horizontal'} barGap={2}>
      {axes}
      {tooltip}
      {key}
      {named.map(({index, ...bar}) => (
        <Bar
          key={bar.dataKey}
          {...bar}
          fill={color(index)}
          maxBarSize={24}
          stackId={stacked ? 'stack' : undefined}
          stroke={stacked ? 'var(--card)' : undefined}
          strokeWidth={stacked ? 1 : 0}
          radius={!stacked || index === named.length - 1 ? rounded : 0}
          isAnimationActive={false}
        />
      ))}
    </BarChart>
  );
}

export function Chart(props: ChartProps) {
  const [asTable, setAsTable] = useState(false);
  const {title, rows, x, series, format, height = 260} = props;
  // Horizontal bars need room per row, or their labels would be dropped.
  const plotHeight = props.kind === 'horizontalBar' ? Math.max(height, rows.length * 28 * Math.max(1, series.length * 0.7) + 40) : height;
  return (
    <figure className="card">
      <figcaption className="card-head">
        <h3>{title}</h3>
        {rows.length > 0 && (
          <button type="button" className="quiet no-print" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
            {asTable ? 'Chart' : 'Table'}
          </button>
        )}
      </figcaption>
      {rows.length === 0 ? (
        <p className="empty" style={{height}}>
          No data yet
        </p>
      ) : asTable ? (
        <DataTable rows={rows} columns={[{key: x}, ...series.map(({key, label}) => ({key, label, format}))]} />
      ) : (
        <ResponsiveContainer width="100%" height={plotHeight}>
          {Plot(props)}
        </ResponsiveContainer>
      )}
    </figure>
  );
}
