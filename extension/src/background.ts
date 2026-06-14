// Background service worker: opens the side panel when the toolbar icon is
// clicked. Kept minimal — the side panel talks to the content script directly
// via chrome.tabs.sendMessage.

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel
    ?.setPanelBehavior?.({ openPanelOnActionClick: true })
    .catch(() => {
      /* older Chrome without setPanelBehavior */
    });
});

chrome.action.onClicked.addListener(async (tab) => {
  if (tab.windowId !== undefined) {
    await chrome.sidePanel?.open?.({ windowId: tab.windowId });
  }
});
