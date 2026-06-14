# Extension — ProfileBoost AI

A Manifest V3 Chrome extension (TypeScript + React side panel) that reads your own LinkedIn profile
and renders recommendations from the local backend. Built with esbuild.

## Build

```bash
npm install
npm run build      # -> dist/ (load unpacked in chrome://extensions)
npm run dev        # watch mode
```

Load in Chrome: `chrome://extensions` → Developer mode → **Load unpacked** → pick `dist/`.

## Test / typecheck

```bash
npm test           # vitest (DOM extraction against tests/fixtures/profile.html)
npm run typecheck
```

## Layout

```
manifest.json              MV3 manifest
scripts/build.mjs          esbuild bundler (background, content, side panel)
src/
  background.ts            opens the side panel
  content/
    sections.ts            section heading labels (about/experience/...) + noise filter
    extract.ts             pure DOM -> profile text extractor (unit tested)
    index.ts               content script entry (responds to EXTRACT_PROFILE)
  lib/
    api.ts                 typed client for the local backend
    types.ts               shapes mirroring backend schemas
    extract-bridge.ts      side panel -> active tab messaging
    messages.ts            message protocol
  sidepanel/
    App.tsx                4-step flow: import -> resume -> intake -> recommendations
    components/            HealthBanner, ResumeUpload, IntakeChat, Report
    styles.css
```

## Notes on LinkedIn extraction

LinkedIn's markup is obfuscated — hashed class names that rotate, no stable element IDs, and no
JSON-LD — so per-field CSS selectors break constantly. Instead, `extract.ts` anchors on the visible
section **heading text** ("About", "Experience", "Skills", ...), which stays human-readable, collects
each section's text, and the backend LLM structures it (the same path used for resumes). The only thing
to maintain is the heading label map in `src/content/sections.ts`. `extract.ts` emits warnings when the
top card or known sections can't be found.

## License

MIT — see the [`LICENSE`](../LICENSE) at the repo root. All dependencies are permissively licensed
(MIT / BSD / Apache-2.0).
