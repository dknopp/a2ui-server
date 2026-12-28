/** The catalog as the server needs it: schemas only, for validating and describing components. */
import {Catalog, type ComponentApi} from '@a2ui/web_core';
import {basicCatalog} from '@a2ui/web_core/catalogs/basic/v1';
import {CANVAS_COMPONENTS, CATALOG_ID} from '../shared/components.ts';

export const catalog = (basicCatalog as unknown as Catalog<ComponentApi>).derive({
  catalogId: CATALOG_ID,
  components: [...basicCatalog.components.keys(), ...(CANVAS_COMPONENTS as unknown as ComponentApi[])],
});

type Json = Record<string, any>;

/** Properties and required names of a component definition, with its allOf parts merged. */
function flatten(definition: Json): {properties: Json; required: string[]} {
  const merged = {properties: {...definition.properties} as Json, required: [...(definition.required ?? [])]};
  for (const part of definition.allOf ?? []) {
    if (String(part.$ref ?? '').endsWith('/Checkable')) merged.properties['@checks'] = {type: 'CheckRule[]'};
    const inner = flatten(part);
    Object.assign(merged.properties, inner.properties);
    merged.required.push(...inner.required);
  }
  return merged;
}

/** A property's type in a few characters: the referenced name, the enum values, or the JSON type. */
function typeName(property: Json): string {
  if (property.$ref) return String(property.$ref).split('/').at(-1)!;
  if (property.enum) return property.enum.length > 12 ? 'one of many, see its schema' : property.enum.join('|');
  if (property.const !== undefined) return JSON.stringify(property.const);
  if (property.type === 'array') return `${typeName(property.items ?? {})}[]`;
  if (property.type === 'object' && property.properties) {
    const required = new Set(property.required ?? []);
    const fields = Object.entries<Json>(property.properties).map(
      ([name, value]) => `${name}${required.has(name) ? '' : '?'}: ${typeName(value)}`,
    );
    return `{${fields.join(', ')}}`;
  }
  for (const key of ['allOf', 'anyOf', 'oneOf']) if (property[key]?.length) return typeName(property[key][0]);
  return property.type ?? 'any';
}

/** One line per component: `Name(required: type, optional?: type)`. */
export function componentSummary(): string {
  const components = catalog.toJson().components as Record<string, Json>;
  return Object.entries(components)
    .map(([name, definition]) => {
      const {properties, required} = flatten(definition);
      const fields = Object.entries<Json>(properties)
        .filter(([key]) => !['component', 'id', 'weight', 'accessibility', '@accessibility'].includes(key))
        .map(([key, value]) => `${key}${required.includes(key) ? '' : '?'}: ${typeName(value)}`);
      return `${name}(${fields.join(', ')})`;
    })
    .join('\n');
}

/** Full JSON Schema of the named components; throws for a name the catalog lacks. */
export function componentSchemas(names: string[]): Record<string, unknown> {
  const components = catalog.toJson().components as Record<string, unknown>;
  const unknown = names.filter(name => !(name in components));
  if (unknown.length) {
    throw new Error(`Unknown component(s): ${unknown.join(', ')}. Available: ${Object.keys(components).join(', ')}`);
  }
  return Object.fromEntries(names.map(name => [name, components[name]]));
}
