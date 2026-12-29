import {DataModel} from '@a2ui/web_core';

/**
 * Make a surface's data change by replacement.
 *
 * web_core (0.19) edits lists and objects in place, and skips redrawing a component whose old and new values are equal.
 * The old value it compares with is often the very object it just edited, so a row added to a list never showed.
 */
export function replaceOnChange(model: DataModel): DataModel {
  const replace = model.set.bind(model);
  model.set = (path: string, value: unknown, preserveNull?: boolean) => {
    const next = new DataModel(model.get('/')); // a copy
    next.set(path, value, preserveNull);
    return replace('/', next.get('/'));
  };
  return model;
}
