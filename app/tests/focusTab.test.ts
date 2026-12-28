/** The macOS tab switcher, run against stand-ins for the browsers it scripts. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const script = readFileSync(join(import.meta.dirname, '../../src/a2ui_server/focus_tab.js'), 'utf8');
const PAGE = 'http://127.0.0.1:8780';

function fakeBrowser(windows: string[][], running = true) {
  const fakes = windows.map(urls => {
    const tabs = urls.map(url => ({url: () => url}));
    return {tabs: Object.assign(() => tabs, tabs), index: 0, activeTabIndex: 0, currentTab: undefined as unknown};
  });
  const app = {activated: false, running: () => running, windows: () => fakes, activate: () => void (app.activated = true)};
  return {app, windows: fakes};
}

function focus(browsers: Record<string, ReturnType<typeof fakeBrowser>>): string {
  const Application = (name: string) => {
    if (!browsers[name]) throw new Error("Application can't be found");
    return browsers[name].app;
  };
  return runInNewContext(`${script}; run([${JSON.stringify(PAGE)}])`, {Application});
}

test('switches to the canvas tab in whichever window has it', () => {
  const chrome = fakeBrowser([['https://example.com/'], ['https://example.org/', `${PAGE}/#/ops`]]);
  assert.equal(focus({'Google Chrome': chrome}), 'Google Chrome');
  assert.deepEqual([chrome.windows[1]!.activeTabIndex, chrome.windows[1]!.index, chrome.app.activated], [2, 1, true]);
  assert.equal(chrome.windows[0]!.activeTabIndex, 0);
});

test('Safari selects tabs its own way', () => {
  const safari = fakeBrowser([['https://example.com/', `${PAGE}/#/ops`]]);
  assert.equal(focus({Safari: safari}), 'Safari');
  assert.equal(safari.windows[0]!.currentTab, safari.windows[0]!.tabs[1]);
});

test('leaves everything alone when no browser has the canvas', () => {
  const other = fakeBrowser([['http://127.0.0.1:87801/', 'http://127.0.0.1:9000/#/ops']]);
  const closed = fakeBrowser([[`${PAGE}/#/ops`]], false);
  assert.equal(focus({'Google Chrome': other, Safari: closed}), '');
  assert.equal(other.app.activated, false);
});
