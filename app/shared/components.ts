/** Schemas of the components this canvas adds to A2UI's basic catalog. Used by the server and the page. */
import {CommonSchemas} from '@a2ui/web_core/v1_0';
import {z} from 'zod';

export const CATALOG_ID = 'local.a2ui-server:canvas/v1';

/** A2UI finds a property's type in its description, so a custom description has to keep the reference. */
function describe<Name extends 'DynamicString' | 'DynamicValue' | 'DynamicStringList'>(name: Name, text: string) {
  return CommonSchemas[name].describe(`REF:#/$defs/${name}|${text}`) as (typeof CommonSchemas)[Name];
}

const Format = z
  .enum(['number', 'compact', 'percent', 'usd', 'eur', 'gbp', 'date', 'datetime', 'text'])
  .describe('How to display the values. "percent" expects a fraction: 0.42 shows as 42%.');
export type ValueFormat = z.infer<typeof Format>;

const Tone = z
  .enum(['neutral', 'active', 'good', 'warning', 'critical'])
  .describe('Meaning of the value; shown with an icon as well as a color. "active" is for work under way.');
export type ToneName = z.infer<typeof Tone>;

const weight = z.number().describe('Relative width inside a Row, like CSS flex-grow.').optional();

export const GridApi = {
  name: 'Grid',
  schema: z
    .object({
      children: CommonSchemas.ChildList,
      minWidth: z.number().min(80).max(1200).describe('Narrowest a cell may get, in px (default 240).').optional(),
      weight,
    })
    .strict()
    .describe('Responsive equal-width grid that wraps on narrow windows. Use for rows of Stats and charts.'),
};

export const StatApi = {
  name: 'Stat',
  schema: z
    .object({
      label: CommonSchemas.DynamicString,
      value: CommonSchemas.DynamicValue,
      format: Format.optional(),
      delta: describe('DynamicString', 'Change versus a named period, e.g. "+12% vs last week".').optional(),
      tone: Tone.optional(),
      weight,
    })
    .strict()
    .describe('One headline number with its label.'),
};

export const ChartApi = {
  name: 'Chart',
  schema: z
    .object({
      kind: z.enum(['line', 'area', 'bar', 'stackedBar', 'horizontalBar', 'donut']),
      title: CommonSchemas.DynamicString,
      data: describe('DynamicValue', 'Array of row objects; bind it with {"@path": "/..."}.'),
      x: z.string().describe('Row key holding the category or time label.'),
      series: z
        .array(z.object({key: z.string(), label: z.string().optional()}).strict())
        .min(1)
        .max(8)
        .describe('Row keys holding the numbers to plot. A donut uses only the first.'),
      format: Format.optional(),
      height: z.number().min(120).max(900).describe('Plot height in px (default 260).').optional(),
      weight,
    })
    .strict()
    .describe('Chart with a legend, tooltips and a built-in table view. One y-axis: put differing units in two charts.'),
};

export const TableApi = {
  name: 'Table',
  schema: z
    .object({
      title: CommonSchemas.DynamicString.optional(),
      columns: z
        .array(
          z
            .object({
              key: z.string(),
              label: z.string().optional(),
              format: Format.optional(),
              align: z.enum(['start', 'end']).optional(),
            })
            .strict(),
        )
        .min(1),
      rows: describe('DynamicValue', 'Array of row objects; bind it with {"@path": "/..."}.'),
      rowKey: z.string().describe('Row key that identifies a row. Required with `selected`.').optional(),
      selected: describe('DynamicStringList', 'Bind to a list in the data to add a checkbox per row; it holds the rowKey values of the ticked rows.',
      ).optional(),
      weight,
    })
    .strict()
    .describe('Table the user can sort by clicking a header.'),
};

export const BadgeApi = {
  name: 'Badge',
  schema: z
    .object({text: CommonSchemas.DynamicString, tone: Tone.optional(), weight})
    .strict()
    .describe('Short status label.'),
};

export const MeterApi = {
  name: 'Meter',
  schema: z
    .object({
      label: CommonSchemas.DynamicString,
      value: CommonSchemas.DynamicNumber,
      max: z.number().positive().describe('Full scale (default 100).').optional(),
      tone: Tone.optional(),
      weight,
    })
    .strict()
    .describe('Progress or usage bar.'),
};

const Lane = z
  .object({
    key: z.string().describe("What an item's `lane` says to be in this lane."),
    label: z.string(),
    tone: Tone.optional(),
    folded: z.boolean().describe('Start closed, showing only the label and count. For finished work.').optional(),
  })
  .strict();
export type BoardLane = z.infer<typeof Lane>;

export const BoardApi = {
  name: 'Board',
  schema: z
    .object({
      lanes: z.array(Lane).min(1).max(8).describe('In the order work moves through them.'),
      items: describe(
        'DynamicValue',
        'Array of {key, title, lane, summary?, tag?, links?: [{label, url}]}; bind it with {"@path": "/..."}. ' +
          '`lane` is the key of a lane, `summary` is plain text, and `url` must be http or https. ' +
          'Move a card by updating only its lane, e.g. {"path": "/items/3/lane", "value": "done"}.',
      ),
      weight,
    })
    .strict()
    .describe('Lanes of cards colored by lane, for tasks, tickets or pull requests by stage.'),
};

export const CANVAS_COMPONENTS = [GridApi, StatApi, ChartApi, TableApi, BadgeApi, MeterApi, BoardApi];
