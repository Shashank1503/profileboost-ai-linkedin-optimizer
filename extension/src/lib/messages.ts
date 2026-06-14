// Message protocol between the side panel and the content script.

export interface ExtractRequest {
  type: "EXTRACT_PROFILE";
}

export interface ExtractResponse {
  type: "EXTRACT_PROFILE_RESULT";
  text: string;
  sections: Record<string, string>;
  warnings: string[];
  sectionsFound: string[];
}

export type ExtensionMessage = ExtractRequest | ExtractResponse;
