import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { extractProfileText } from "./extract";

const here = dirname(fileURLToPath(import.meta.url));
const fixture = readFileSync(
  resolve(here, "../../tests/fixtures/profile.html"),
  "utf-8"
);

function docFrom(html: string): Document {
  return new DOMParser().parseFromString(html, "text/html");
}

describe("extractProfileText", () => {
  it("finds the known profile sections by heading text", () => {
    const { sectionsFound } = extractProfileText(docFrom(fixture));
    expect(sectionsFound).toContain("about");
    expect(sectionsFound).toContain("experience");
    expect(sectionsFound).toContain("education");
    expect(sectionsFound).toContain("skills");
    expect(sectionsFound).toContain("licenses & certifications");
  });

  it("captures the top card (name, headline, location)", () => {
    const { text } = extractProfileText(docFrom(fixture));
    expect(text).toContain("## profile");
    expect(text).toContain("Shashank Gupta");
    expect(text).toContain("Backend Engineer at Acme");
    expect(text).toContain("Bengaluru");
  });

  it("includes section content under canonical headings", () => {
    const { text } = extractProfileText(docFrom(fixture));
    expect(text).toContain("## about");
    expect(text).toContain("Backend engineer with 8 years");
    expect(text).toContain("## experience");
    expect(text).toContain("Senior Backend Engineer");
    expect(text).toContain("Acme Corp");
    expect(text).toContain("## skills");
    expect(text).toContain("Python");
  });

  it("normalizes counts in headings (Skills (61) -> skills)", () => {
    const { sectionsFound } = extractProfileText(docFrom(fixture));
    expect(sectionsFound).not.toContain("skills (61)");
    expect(sectionsFound).toContain("skills");
  });

  it("skips noise sections like Suggested for you / Analytics", () => {
    const { text } = extractProfileText(docFrom(fixture));
    expect(text).not.toContain("## suggested for you");
    expect(text).not.toContain("231 profile views");
  });

  it("does not let promo/analytics nested in the top card pollute the header", () => {
    const { text } = extractProfileText(docFrom(fixture));
    const header = text.split("## about")[0];
    expect(header).toContain("Shashank Gupta");
    expect(header).toContain("Bengaluru");
    expect(header).not.toContain("231 profile views");
    expect(header).not.toContain("Try Premium for free");
  });

  it("dedupes the screen-reader text duplicates", () => {
    const { text } = extractProfileText(docFrom(fixture));
    const occurrences = text.split("Senior Backend Engineer").length - 1;
    expect(occurrences).toBe(1);
  });

  it("drops UI noise lines like '…see more'", () => {
    const { text } = extractProfileText(docFrom(fixture));
    expect(text).not.toContain("…see more");
  });

  it("exposes verbatim per-section text for the backend", () => {
    const { sections } = extractProfileText(docFrom(fixture));
    expect(sections.about).toContain("Backend engineer with 8 years");
    expect(sections.about).not.toContain("…see more");
    expect(sections.profile).toContain("Shashank Gupta");
    expect(sections.profile).not.toContain("231 profile views");
  });

  it("returns warnings and empty text for an empty document", () => {
    const { text, sections, warnings, sectionsFound } = extractProfileText(
      docFrom("<html><body><main></main></body></html>")
    );
    expect(text).toBe("");
    expect(sections).toEqual({});
    expect(sectionsFound).toEqual([]);
    expect(warnings.length).toBeGreaterThan(0);
  });
});
