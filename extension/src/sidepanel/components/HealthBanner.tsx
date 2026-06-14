import { useEffect, useState } from "react";

import { api } from "../../lib/api";

export function HealthBanner() {
  const [online, setOnline] = useState<boolean | null>(null);
  const [model, setModel] = useState("");

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const h = await api.health();
        if (active) {
          setOnline(true);
          setModel(`${h.llm_provider}/${h.llm_model}`);
        }
      } catch {
        if (active) setOnline(false);
      }
    };
    check();
    const id = setInterval(check, 5000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, []);

  if (online === null) return <div className="banner">Checking local engine…</div>;
  if (!online) {
    return (
      <div className="banner down">
        Local engine offline. Start it: <code>uvicorn app.main:app --port 8000</code>
      </div>
    );
  }
  return <div className="banner up">Local engine online · {model}</div>;
}
