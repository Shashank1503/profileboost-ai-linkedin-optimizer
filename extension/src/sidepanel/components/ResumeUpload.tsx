import { useState } from "react";

import { api, BackendError } from "../../lib/api";
import type { ProfileResponse } from "../../lib/types";

export function ResumeUpload({
  onUploaded,
}: {
  onUploaded: (resp: ProfileResponse) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState("");

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError("");
    setName(file.name);
    try {
      const resp = await api.uploadResume(file);
      onUploaded(resp);
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2>2 · Upload your resume</h2>
      <p className="hint">PDF, DOCX, or an image. Parsed locally and merged with your profile.</p>
      <label className="primary" style={{ display: "inline-block" }}>
        {busy ? "Parsing…" : "Choose file"}
        <input
          type="file"
          accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.tiff,.bmp"
          onChange={handleFile}
          disabled={busy}
          style={{ display: "none" }}
        />
      </label>
      {name && !error && <p className="muted">Uploaded: {name}</p>}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
