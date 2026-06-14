// Side-panel-side helper to ask the content script on the active LinkedIn tab
// to extract the profile.

import type { ExtractResponse } from "./messages";

async function sendExtract(tabId: number): Promise<ExtractResponse | undefined> {
  return (await chrome.tabs.sendMessage(tabId, {
    type: "EXTRACT_PROFILE",
  })) as ExtractResponse | undefined;
}

export async function extractFromActiveTab(): Promise<{
  text: string;
  sections: Record<string, string>;
  warnings: string[];
  sectionsFound: string[];
}> {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id || !tab.url?.includes("linkedin.com")) {
    throw new Error("Open your LinkedIn profile tab, then try again.");
  }
  const tabId = tab.id;

  let resp: ExtractResponse | undefined;
  try {
    resp = await sendExtract(tabId);
  } catch {
    // No content script in this tab (e.g. it was open before the extension
    // was reloaded). Inject it on demand, then retry once.
    try {
      await chrome.scripting.executeScript({
        target: { tabId },
        files: ["content.js"],
      });
      resp = await sendExtract(tabId);
    } catch {
      throw new Error(
        "Couldn't connect to the LinkedIn tab. Refresh the LinkedIn page, then try again."
      );
    }
  }

  if (!resp || resp.type !== "EXTRACT_PROFILE_RESULT") {
    throw new Error("Could not read the page. Reload your LinkedIn tab.");
  }
  return {
    text: resp.text,
    sections: resp.sections,
    warnings: resp.warnings,
    sectionsFound: resp.sectionsFound,
  };
}
