// Content script: runs on linkedin.com. On request from the side panel, it
// extracts the current profile and returns it. It performs no network calls
// and never modifies the page.

import type { ExtensionMessage } from "../lib/messages";
import { extractProfileText } from "./extract";

chrome.runtime.onMessage.addListener(
  (message: ExtensionMessage, _sender, sendResponse) => {
    if (message.type === "EXTRACT_PROFILE") {
      const { text, sections, warnings, sectionsFound } =
        extractProfileText(document);
      sendResponse({
        type: "EXTRACT_PROFILE_RESULT",
        text,
        sections,
        warnings,
        sectionsFound,
      });
    }
    // Synchronous response; no need to return true.
  }
);
