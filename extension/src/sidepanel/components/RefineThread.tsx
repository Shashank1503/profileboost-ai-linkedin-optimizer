import { useEffect, useState } from "react";

import { api, BackendError } from "../../lib/api";
import type { RefineMessage } from "../../lib/types";

interface Props {
  recId: string;
  // Called with the new suggestion text whenever a refine succeeds, so the
  // parent card can update what its Copy button yields.
  onRevised: (suggestion: string) => void;
}

export function RefineThread({ recId, onRevised }: Props) {
  const [messages, setMessages] = useState<RefineMessage[]>([]);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getRefineThread(recId)
      .then((t) => active && setMessages(t.thread))
      .catch((err) =>
        active && setError(err instanceof BackendError ? err.message : String(err))
      );
    return () => {
      active = false;
    };
  }, [recId]);

  async function send() {
    const text = instruction.trim();
    if (!text) return;
    const previous = messages;
    setInstruction("");
    setBusy(true);
    setError("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    try {
      const resp = await api.refineRecommendation(recId, text);
      setMessages(resp.thread);
      onRevised(resp.recommendation.suggestion);
    } catch (err) {
      // Roll back the optimistic bubble and restore the text so the user can retry.
      setMessages(previous);
      setInstruction(text);
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="refine">
      <div className="chat">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.content}
          </div>
        ))}
        <div className="row">
          <input
            type="text"
            value={instruction}
            placeholder="e.g. add the keyword 'platform engineering'…"
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
            disabled={busy}
          />
          <button className="primary" onClick={send} disabled={busy}>
            {busy ? "Refining…" : "Refine"}
          </button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
