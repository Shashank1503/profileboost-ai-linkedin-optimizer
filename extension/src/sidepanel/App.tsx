import { useEffect, useState } from "react";

import { api, BackendError } from "../lib/api";
import { extractFromActiveTab } from "../lib/extract-bridge";
import type { Gap, RecommendationReport } from "../lib/types";
import { HealthBanner } from "./components/HealthBanner";
import { IntakeChat } from "./components/IntakeChat";
import { Report } from "./components/Report";
import { ResumeUpload } from "./components/ResumeUpload";

export function App() {
  const [imported, setImported] = useState(false);
  const [gaps, setGaps] = useState<Gap[]>([]);
  const [importing, setImporting] = useState(false);
  const [importMsg, setImportMsg] = useState("");
  const [error, setError] = useState("");
  const [report, setReport] = useState<RecommendationReport | null>(null);
  const [generating, setGenerating] = useState(false);
  const [genSeconds, setGenSeconds] = useState(0);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [profileResp, recs] = await Promise.all([
          api.getProfile(),
          api.getRecommendations(),
        ]);
        if (!active) return;
        const p = profileResp.profile;
        const hasProfile = Boolean(
          p.headline ||
            p.about ||
            p.experiences.length ||
            p.skills.length
        );
        if (hasProfile) {
          setImported(true);
          setGaps(profileResp.gaps);
        }
        if (recs.recommendations.length > 0) {
          setReport(recs);
          setImported(true); // ensure the recommendations card (which renders the report) is visible
        }
      } catch {
        // Backend down / no data yet — HealthBanner already surfaces connectivity;
        // nothing to restore, so leave the initial empty state.
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  async function importProfile() {
    setImporting(true);
    setError("");
    setImportMsg("");
    try {
      const { text, sections, warnings, sectionsFound } =
        await extractFromActiveTab();
      if (!text.trim()) {
        throw new Error(
          warnings.join(" ") ||
            "Couldn't read any profile text. Open your own LinkedIn profile page and retry."
        );
      }
      const resp = await api.importProfileText(text, sections, sectionsFound);
      setGaps(resp.gaps);
      setImported(true);
      const headline = resp.profile.headline || "your profile";
      setImportMsg(
        warnings.length
          ? `Imported "${headline}". Notes: ${warnings.join(" ")}`
          : `Imported "${headline}".`
      );
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setImporting(false);
    }
  }

  async function generate() {
    setGenerating(true);
    setGenSeconds(0);
    setError("");
    // Cloud models can take ~30-60s; tick a counter so the UI clearly shows
    // it's still working rather than appearing frozen.
    const startedAt = Date.now();
    const timer: ReturnType<typeof setInterval> = setInterval(
      () => setGenSeconds(Math.round((Date.now() - startedAt) / 1000)),
      1000
    );
    try {
      setReport(await api.generateRecommendations());
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      clearInterval(timer);
      setGenerating(false);
    }
  }

  async function wipe() {
    await api.deleteData();
    setImported(false);
    setGaps([]);
    setReport(null);
    setImportMsg("");
  }

  return (
    <div className="app">
      <header className="app-bar">
        <span>ProfileBoost AI</span>
        <small>Local-first · your data stays on your machine</small>
      </header>
      <main className="content">
        <HealthBanner />

        <div className="card">
          <h2>1 · Import your LinkedIn profile</h2>
          <p className="hint">
            Open your LinkedIn profile in the active tab, then import it. Nothing is
            scraped from anyone else.
          </p>
          <button className="primary" onClick={importProfile} disabled={importing}>
            {importing ? "Importing…" : "Import from active tab"}
          </button>
          {importMsg && <p className="muted">{importMsg}</p>}
          {gaps.length > 0 && (
            <p className="muted">
              Detected {gaps.length} area(s) to improve — we'll cover them in intake.
            </p>
          )}
        </div>

        {imported && <ResumeUpload onUploaded={(r) => setGaps(r.gaps)} />}

        {imported && <IntakeChat onComplete={() => undefined} />}

        {imported && (
          <div className="card">
            <h2>4 · Recommendations</h2>
            <p className="hint">
              Generate a profile report optimized for recruiter discoverability.
            </p>
            <button className="primary" onClick={generate} disabled={generating}>
              {generating ? "Analyzing…" : "Generate recommendations"}
            </button>
            {generating && (
              <p className="muted">
                Analyzing your profile… {genSeconds}s. Cloud models (Bedrock) can
                take up to a minute.
              </p>
            )}
            {report && <div style={{ marginTop: 12 }}><Report report={report} /></div>}
          </div>
        )}

        {error && <p className="error">{error}</p>}

        <div className="footer-actions">
          <span className="muted">v0.1 · Phase 1 MVP</span>
          <button className="ghost" onClick={wipe}>
            Delete all my data
          </button>
        </div>
      </main>
    </div>
  );
}
