// LinkedIn rotates its CSS class names (they are obfuscated hashes), so we
// cannot anchor on classes or stable element IDs. The one thing that stays
// human-readable is the section *heading text* ("About", "Experience", ...).
// This module maps those headings to canonical section names and flags the
// non-profile sections we want to skip.

const SECTION_ALIASES: Record<string, string> = {
  about: "about",
  experience: "experience",
  "work experience": "experience",
  education: "education",
  skills: "skills",
  "licenses & certifications": "licenses & certifications",
  "licenses and certifications": "licenses & certifications",
  certifications: "licenses & certifications",
  "honors & awards": "honors & awards",
  "honors and awards": "honors & awards",
  projects: "projects",
  volunteering: "volunteering",
  "volunteer experience": "volunteering",
  courses: "courses",
  languages: "languages",
  publications: "publications",
  organizations: "organizations",
};

const NOISE_LABELS = new Set([
  "suggested for you",
  "analytics",
  "services",
  "featured",
  "activity",
  "interests",
  "recommendations",
]);

const NOISE_PATTERNS =
  /notification|suggested|promoted|people you may know|people also viewed|more profiles|you might|ad\b/;

/** Lowercase, trim, collapse whitespace, and drop trailing "(123)" counts. */
export function normalizeLabel(text: string | null | undefined): string {
  return (text ?? "")
    .replace(/\s+/g, " ")
    .replace(/\s*\(\d[\d,]*\)\s*$/, "")
    .trim()
    .toLowerCase();
}

/** Canonical profile-section name for a heading, or null if not a known one. */
export function canonicalSection(label: string): string | null {
  return SECTION_ALIASES[label] ?? null;
}

/** True for sections that are LinkedIn chrome / recommendations, not profile data. */
export function isNoiseSection(label: string): boolean {
  if (!label) return false;
  return NOISE_LABELS.has(label) || NOISE_PATTERNS.test(label);
}
