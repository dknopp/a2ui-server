// Switches to the browser tab showing the canvas and returns the browser's name; empty if there is none (macOS, JXA).
function run([pageUrl]) {
  for (const name of ['Google Chrome', 'Safari', 'Microsoft Edge', 'Brave Browser', 'Vivaldi']) {
    try {
      const browser = Application(name);
      if (!browser.running()) continue;
      for (const window of browser.windows()) {
        const position = window.tabs().findIndex(tab => (tab.url() || '').startsWith(`${pageUrl}/`));
        if (position < 0) continue;
        if (name === 'Safari') window.currentTab = window.tabs[position];
        else window.activeTabIndex = position + 1;
        window.index = 1;
        browser.activate();
        return name;
      }
    } catch (error) {
      // Not installed, or the user has not allowed controlling it.
    }
  }
  return '';
}
