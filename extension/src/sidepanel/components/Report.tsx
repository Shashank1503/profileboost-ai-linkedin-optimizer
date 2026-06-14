import { useEffect, useState } from "react";

import { api, BackendError } from "../../lib/api";
import type {
  Recommendation,
  RecommendationAction,
  RecommendationReport,
} from "../../lib/types";
import { RefineThread } from "./RefineThread";

// How each action reads as an instruction the user applies on LinkedIn.
const ACTION_LABELS: Record<RecommendationAction, string> = {
  add: "Add to LinkedIn",
  replace: "Replace on LinkedIn",
  enhance: "Enhance on LinkedIn",
  remove: "Remove from LinkedIn",
  keep: "Keep on LinkedIn",
};

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      className="ghost"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
    >
      {copied ? "Copied ✓" : "Copy"}
    </button>
  );
}

function RecCard({ rec }: { rec: Recommendation }) {
  const actionLabel = ACTION_LABELS[rec.action] ?? "Update on LinkedIn";
  const [suggestion, setSuggestion] = useState(rec.suggestion);
  const [open, setOpen] = useState(false);
  const [reverting, setReverting] = useState(false);
  const [error, setError] = useState("");
  const revised = suggestion !== rec.original_suggestion && rec.original_suggestion !== "";

  useEffect(() => {
    setSuggestion(rec.suggestion);
    setOpen(false);
  }, [rec.id, rec.suggestion]);

  async function revert() {
    setReverting(true);
    setError("");
    try {
      const updated = await api.revertRecommendation(rec.id);
      setSuggestion(updated.suggestion);
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setReverting(false);
    }
  }

  return (
    <div className="rec">
      <div className="meta">
        <span className="tag section">{rec.section}</span>
        <span className={`tag action ${rec.action}`}>{actionLabel}</span>
        <span className={`tag ${rec.priority}`}>{rec.priority} priority</span>
        <span className="tag">find-ability: {rec.discoverability_impact}</span>
      </div>
      {rec.issue && <p className="issue">{rec.issue}</p>}
      <div className="suggestion">
        <div className="suggestion-head">
          <strong>{actionLabel}</strong>
          <CopyButton text={suggestion} />
        </div>
        {suggestion}
      </div>
      {rec.rationale && <p className="muted" style={{ marginTop: 6 }}>{rec.rationale}</p>}
      <div className="rec-actions">
        <button className="ghost" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide follow-up" : "Refine with AI"}
        </button>
        {revised && (
          <button className="ghost" onClick={revert} disabled={reverting}>
            {reverting ? "Reverting…" : "Revert to original"}
          </button>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {open && <RefineThread recId={rec.id} onRevised={setSuggestion} />}
    </div>
  );
}

export function Report({ report }: { report: RecommendationReport }) {
  if (report.recommendations.length === 0) {
    return <p className="muted">No recommendations yet.</p>;
  }
  return (
    <div>
      {report.recommendations.map((rec) => (
        <RecCard key={rec.id} rec={rec} />
      ))}
    </div>
  );
}
