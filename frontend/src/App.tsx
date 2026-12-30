import { useEffect, useState } from "react";

import logo from "./assets/image/logo.png";
import { AskSetuPage } from "./features/ai/AskSetuPage";
import { apiRequest } from "./lib/api-client";

type HealthStatus = {
  status: string;
  service: string;
};

export function App() {
  if (window.location.pathname.startsWith("/ask-setu")) {
    return <AskSetuPage />;
  }

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<HealthStatus>("/health")
      .then(setHealth)
      .catch(() => setError("Backend API is currently unreachable."));
  }, []);

  return (
    <main className="dashboard-page">
      <header className="dashboard-header">
        <div className="brand-lockup">
          <span className="brand-mark">
            <img src={logo} alt="Shiksha Setu logo" />
          </span>
          <span>Shiksha Setu</span>
        </div>
        <nav className="header-nav" aria-label="Primary navigation">
          <a className="outline-button" href="/ask-setu">
            Ask Setu AI
          </a>
        </nav>
      </header>
      <section className="dashboard-content">
        <p className="eyebrow">Bridging Resources · Empowering Girls</p>
        <h1>Every resource can become a new opportunity.</h1>
        <p className="dashboard-intro">
          Phase 0–2 foundation is active. Verified school needs, 7-factor matching, and
          Shiksha AI concierge are ready.
        </p>
        <div className="dashboard-grid">
          <article className="dashboard-card accent-card">
            <span className="card-kicker">API Status</span>
            <strong>{health ? `${health.service} (${health.status})` : "Checking…"}</strong>
            {error && <p>{error}</p>}
          </article>
        </div>
      </section>
    </main>
  );
}

export default App;
