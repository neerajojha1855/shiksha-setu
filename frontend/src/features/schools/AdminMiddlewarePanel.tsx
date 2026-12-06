import { useEffect, useState } from "react";

import { ApiError } from "../../lib/api-client";
import type { AuthState } from "../auth/auth-service";
import {
  fetchAiHealth,
  fetchImpactSummary,
  sweepExpiredReservations,
  type AIHealthResponse,
  type ImpactSummary,
} from "../../services/middleware-api";

export function AdminMiddlewarePanel({ auth }: { auth: AuthState }) {
  const [aiHealth, setAiHealth] = useState<AIHealthResponse | null>(null);
  const [impact, setImpact] = useState<ImpactSummary | null>(null);
  const [sweeping, setSweeping] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load(): Promise<void> {
    try {
      const [healthData, impactData] = await Promise.all([
        fetchAiHealth().catch(() => null),
        fetchImpactSummary(),
      ]);
      setAiHealth(healthData);
      setImpact(impactData);
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to load middleware telemetry.",
      );
    }
  }

  useEffect(() => {
    void load();
  }, [auth.accessToken]);

  async function handleSweep(): Promise<void> {
    setSweeping(true);
    setNotice(null);
    setError(null);
    try {
      const result = await sweepExpiredReservations(auth.accessToken);
      setNotice(
        `Swept ${result.released_count} expired reservation(s), reclaiming ${result.released_units} unit(s).`,
      );
      await load();
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to sweep expired reservations.",
      );
    } finally {
      setSweeping(false);
    }
  }

  return (
    <article className="dashboard-card admin-middleware-panel">
      <div className="ai-panel-header">
        <div>
          <span className="card-kicker">Middleware operations</span>
          <h2>AI health & anti-waste sweeper</h2>
        </div>
        {aiHealth && (
          <span
            className={`ai-status-pill ${aiHealth.available ? "ai-online" : "ai-offline"}`}
            title={aiHealth.detail ?? undefined}
          >
            {aiHealth.provider}: {aiHealth.available ? aiHealth.model : "unavailable"}
          </span>
        )}
      </div>

      {error && <p className="form-error" role="alert">{error}</p>}
      {notice && <p className="notice success" role="status">{notice}</p>}

      {impact && (
        <div className="admin-telemetry-grid">
          <div>
            <span>Verified delivered</span>
            <strong>{impact.verified_delivered_units}</strong>
          </div>
          <div>
            <span>Reserved</span>
            <strong>{impact.reserved_units}</strong>
          </div>
          <div>
            <span>In transit</span>
            <strong>{impact.in_transit_units}</strong>
          </div>
          <div>
            <span>Reclaimed expired</span>
            <strong>{impact.released_expired_units}</strong>
          </div>
        </div>
      )}

      <div className="ai-actions-row">
        <button
          className="primary-button"
          type="button"
          disabled={sweeping}
          onClick={() => void handleSweep()}
        >
          {sweeping ? "Sweeping…" : "Sweep expired reservations"}
        </button>
        <a className="outline-button" href="/impact">
          Open full impact ledger
        </a>
      </div>
    </article>
  );
}
