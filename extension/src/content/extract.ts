// Extract the logged-in user's profile from the LinkedIn DOM as clean text.
//
// LinkedIn's markup is obfuscated (hashed class names, no stable IDs, no
// JSON-LD), so per-field CSS selectors break constantly. Instead we anchor on
// the visible section heading text ("About", "Experience", ...) which is
// stable, grab each section's text, and let the backend LLM structure it (the
// same path used for resumes). Pure function over a Document for unit testing.

import { canonicalSection, isNoiseSection, normalizeLabel } from "./sections";

export interface ExtractTextOutput {
  text: string;
  /** Canonical section name -> verbatim text (incl. "profile" for the top card).
   * The backend uses these to fill free-text fields verbatim so small models
   * can't summarize them away. */
  sections: Record<string, string>;
  warnings: string[];
  sectionsFound: string[];
}

const MAX_TEXT_CHARS = 16000;

const UI_NOISE_LINE =
  /^(see more|see less|…see more|show all|show more|show less|edit|add|message|more|follow|following|connect|save to pdf|open to|enhance profile|·|•)$/i;

/** Text contained directly in an element (its own text nodes, not descendants). */
function directText(el: Element): string {
  let s = "";
  el.childNodes.forEach((n) => {
    if (n.nodeType === 3 /* TEXT_NODE */) s += n.textContent ?? "";
  });
  return s.replace(/\s+/g, " ").trim();
}

function headingOf(section: Element): { raw: string; label: string } {
  const h = section.querySelector("h1, h2, h3");
  const raw = (h?.textContent ?? "").replace(/\s+/g, " ").trim();
  return { raw, label: normalizeLabel(raw) };
}

interface CollectOpts {
  /** Lines to drop (e.g. the section's own heading text). */
  skip: Set<string>;
  /** Return true to NOT descend into a nested <section> subtree. */
  skipSection: (section: Element) => boolean;
}

/**
 * Collect one line per text-bearing element, depth-first. This avoids the
 * word-merging you'd get from textContent on a container, works the same in
 * jsdom and the browser (no innerText dependency), then drops UI noise and the
 * consecutive duplicates LinkedIn emits for screen readers.
 *
 * LinkedIn nests unrelated cards (promos, analytics, other sections) inside the
 * top card and section wrappers, so `skipSection` lets callers prune those
 * nested `<section>` subtrees instead of slurping the whole page.
 */
function collectLines(root: Element, opts: CollectOpts): string[] {
  const raw: string[] = [];
  const visit = (el: Element) => {
    const t = directText(el);
    if (t) raw.push(t);
    for (const child of Array.from(el.children)) {
      if (child.tagName === "SECTION" && opts.skipSection(child)) continue;
      visit(child);
    }
  };
  visit(root);

  const out: string[] = [];
  for (const line of raw) {
    const key = line.toLowerCase();
    if (opts.skip.has(key)) continue;
    if (UI_NOISE_LINE.test(line)) continue;
    if (out.at(-1)?.toLowerCase() === key) continue; // dedupe a11y dupes
    out.push(line);
  }
  return out;
}

/** Nested sections that are themselves a known/noise section are handled (or
 * dropped) at the top level, so prune them to avoid duplication and promo noise. */
function isStructuralSection(section: Element): boolean {
  const { label } = headingOf(section);
  return isNoiseSection(label) || canonicalSection(label) !== null;
}

interface SectionState {
  blocks: string[];
  sections: Record<string, string>;
  sectionsFound: string[];
  seenCanonical: Set<string>;
  header: string;
  sawKnown: boolean;
}

/** Classify one section and fold it into the running extraction state. */
function ingestSection(section: Element, state: SectionState): void {
  const { raw, label } = headingOf(section);
  const canonical = canonicalSection(label);

  if (canonical) {
    if (state.seenCanonical.has(canonical)) return; // outer section already captured
    state.seenCanonical.add(canonical);
    state.sectionsFound.push(canonical);
    state.sawKnown = true;
    // Keep entry sub-cards, but drop nested known/noise sections.
    const body = collectLines(section, {
      skip: new Set([label, raw.toLowerCase()]),
      skipSection: isStructuralSection,
    }).join("\n");
    if (body) {
      state.blocks.push(`## ${canonical}\n${body}`);
      state.sections[canonical] = body;
    }
    return;
  }

  // The intro / top card comes before any known section and isn't chrome.
  // LinkedIn nests promo/analytics cards here, so don't descend into any
  // nested <section> — keep just the intro (name, headline, location).
  if (!state.sawKnown && !state.header && raw && !isNoiseSection(label)) {
    const body = collectLines(section, {
      skip: new Set(),
      skipSection: () => true,
    }).join("\n");
    if (body) {
      state.header = body;
      state.sections.profile = body;
    }
  }
}

export function extractProfileText(doc: Document): ExtractTextOutput {
  const main = doc.querySelector("main") ?? doc.body;
  const sections = Array.from(main.querySelectorAll("section"));

  const state: SectionState = {
    blocks: [],
    sections: {},
    sectionsFound: [],
    seenCanonical: new Set<string>(),
    header: "",
    sawKnown: false,
  };
  for (const section of sections) ingestSection(section, state);

  const { blocks, sectionsFound, header } = state;
  const parts: string[] = [];
  if (header) parts.push(`## profile\n${header}`);
  parts.push(...blocks);
  const text = parts.join("\n\n").slice(0, MAX_TEXT_CHARS).trim();

  const warnings: string[] = [];
  if (!header) {
    warnings.push("Couldn't find your profile's top card (name/headline).");
  }
  if (sectionsFound.length === 0) {
    warnings.push(
      "Couldn't find About/Experience/Skills sections — open your own profile page and scroll down once, then retry."
    );
  } else if (!sectionsFound.includes("about")) {
    warnings.push("No About section found.");
  }

  return { text, sections: state.sections, warnings, sectionsFound };
}
