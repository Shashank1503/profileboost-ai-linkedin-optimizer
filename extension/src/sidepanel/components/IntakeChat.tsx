import { useState } from "react";

import { api, BackendError } from "../../lib/api";

interface Turn {
  role: "assistant" | "user";
  text: string;
}

export function IntakeChat({ onComplete }: { onComplete: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const resp = await api.startIntake();
      setSessionId(resp.session_id);
      setStarted(true);
      if (resp.done || !resp.question) {
        setDone(true);
        onComplete();
      } else {
        setTurns([{ role: "assistant", text: resp.question.question }]);
      }
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (!answer.trim() || sessionId === null) return;
    const myAnswer = answer.trim();
    setTurns((t) => [...t, { role: "user", text: myAnswer }]);
    setAnswer("");
    setBusy(true);
    try {
      const resp = await api.answerIntake(sessionId, myAnswer);
      if (resp.done || !resp.question) {
        setDone(true);
        onComplete();
      } else {
        setTurns((t) => [...t, { role: "assistant", text: resp.question!.question }]);
      }
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2>3 · Quick intake</h2>
      <p className="hint">A few AI questions to fill gaps and tailor your recommendations.</p>
      {!started ? (
        <button className="primary" onClick={start} disabled={busy}>
          {busy ? "Starting…" : "Start intake"}
        </button>
      ) : (
        <div className="chat">
          {turns.map((t, i) => (
            <div key={i} className={`bubble ${t.role}`}>
              {t.text}
            </div>
          ))}
          {done ? (
            <p className="muted">Intake complete ✓</p>
          ) : (
            <div className="row">
              <input
                type="text"
                value={answer}
                placeholder="Type your answer…"
                onChange={(e) => setAnswer(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && send()}
                disabled={busy}
              />
              <button className="primary" onClick={send} disabled={busy}>
                Send
              </button>
            </div>
          )}
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
