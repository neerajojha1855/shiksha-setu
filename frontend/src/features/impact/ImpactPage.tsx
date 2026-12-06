import { useEffect, useState } from "react";

import { ApiError } from "../../lib/api-client";
import { loadAuth, type AuthState } from "../auth/auth-service";
import {
  fetchAiHealth,
  fetchImpactSummary,
  summarizeImpactWithAi,
  type AIHealthResponse,
  type ImpactSummary,
  type ImpactSummaryNarrative,
} from "../../services/middleware-api";

export function ImpactPage() {
  const [auth] = useState<AuthState | null>(loadAuth);
  const [impact, setImpact] = useState<ImpactSummary | null>(null);
  const [aiHealth, setAiHealth] = useState<AIHealthResponse | null>(null);
  const [audience, setAudience] = useState<"public" | "donor" | "school">("public");
  const [narrative, setNarrative] = useState<ImpactSummaryNarrative | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      fetchImpactSummary(),
      fetchAiHealth().catch(() => null),
    ])
      .then(([impactData, healthData]) => {
        setImpact(impactData);
        setAiHealth(healthData);
      })
      .catch((requestError) => {
        setError(
          requestError instanceof ApiError
            ? requestError.message
            : "Unable to load verified impact metrics.",
        );
      });
  }, []);

  async function generateNarrative(): Promise<void> {
    if (!auth) return;
    setAiLoading(true);
    setAiError(null);
    try {
      const result = await summarizeImpactWithAi(audience, auth.accessToken);
      setNarrative(result);
    } catch (requestError) {
      setAiError(
        requestError instanceof ApiError
          ? requestError.message
          : "Groq AI summary is currently unavailable.",
      );
    } finally {
      setAiLoading(false);
    }
  }

  return (
    <main className="discovery-page impact-page">
      <header className="discovery-header">
        <div>
          <p className="eyebrow">Verified impact ledger</p>
          <h1>Every unit tracked from listing to verified school receipt.</h1>
          <p>
            Shipped items are never counted as verified deliveries. Expired reservations are
            automatically reclaimed to prevent supply waste.
          </p>
        </div>
        <nav className="header-nav" aria-label="Primary navigation">
          <a className="outline-button" href="/needs">Needs directory</a>
          <a className="outline-button" href="/">{auth ? "Workspace" : "Sign in"}</a>
        </nav>
      </header>

      <section className="discovery-content" aria-label="Impact ledger">
        {error && <p className="form-error" role="alert">{error}</p>}
        {!impact && !error && <p className="discovery-state">Loading impact ledger…</p>}

        {impact && (
          <>
            <div className="impact-metrics-grid">
              <article className="dashboard-card accent-card">
                <span className="card-kicker">Verified delivered</span>
                <strong className="metric-figure">{impact.verified_delivered_units}</strong>
                <p>Units confirmed received by verified schools.</p>
              </article>
              <article className="dashboard-card">
                <span className="card-kicker">Schools served</span>
                <strong className="metric-figure">{impact.verified_schools_served}</strong>
                <p>Approved schools with verified deliveries.</p>
              </article>
              <article className="dashboard-card">
                <span className="card-kicker">Fulfillment rate</span>
                <strong className="metric-figure">{impact.fulfillment_rate_percent}%</strong>
                <p>Verified delivered vs. total requested units.</p>
              </article>
              <article className="dashboard-card">
                <span className="card-kicker">Waste reclaimed</span>
                <strong className="metric-figure">{impact.released_expired_units}</strong>
                <p>Expired unshipped units returned to active pool.</p>
              </article>
            </div>

            <article className="dashboard-card impact-table-card">
              <span className="card-kicker">Pipeline separation</span>
              <h2>Supply-chain state breakdown</h2>
              <div className="impact-table-wrap">
                <table className="impact-table">
                  <thead>
                    <tr>
                      <th>Stage</th>
                      <th>Units</th>
                      <th>Definition</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Listed active inventory</td>
                      <td><strong>{impact.listed_units}</strong></td>
                      <td>Total units in active donor listings.</td>
                    </tr>
                    <tr>
                      <td>Reserved</td>
                      <td><strong>{impact.reserved_units}</strong></td>
                      <td>Row-locked units assigned to accepted matches awaiting dispatch.</td>
                    </tr>
                    <tr>
                      <td>In transit</td>
                      <td><strong>{impact.in_transit_units}</strong></td>
                      <td>Dispatched units on their way to schools (not counted as delivered).</td>
                    </tr>
                    <tr>
                      <td>Received (pending verification)</td>
                      <td><strong>{impact.received_unverified_units}</strong></td>
                      <td>Marked arrived or receipt-submitted, awaiting final verification.</td>
                    </tr>
                    <tr>
                      <td>Verified delivered</td>
                      <td><strong>{impact.verified_delivered_units}</strong></td>
                      <td>Confirmed received and verified — the sole source of completed impact.</td>
                    </tr>
                    <tr>
                      <td>Active published needs</td>
                      <td><strong>{impact.active_needs_count}</strong></td>
                      <td>Open requests from verified schools currently seeking support.</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </article>

            <article className="dashboard-card ai-panel">
              <div className="ai-panel-header">
                <div>
                  <span className="card-kicker">Advisory AI summary</span>
                  <h2>Groq impact brief</h2>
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
              {auth ? (
                <div className="ai-controls-row">
                  <label className="ai-select-label">
                    Audience
                    <select
                      value={audience}
                      onChange={(event) =>
                        setAudience(event.target.value as "public" | "donor" | "school")
                      }
                    >
                      <option value="public">Public overview</option>
                      <option value="donor">Donor view</option>
                      <option value="school">School view</option>
                    </select>
                  </label>
                  <button
                    className="primary-button"
                    type="button"
                    disabled={aiLoading}
                    onClick={() => void generateNarrative()}
                  >
                    {aiLoading ? "Generating…" : "Generate AI Impact Brief"}
                  </button>
                </div>
              ) : (
                <p>
                  <a className="text-button strong" href="/">Sign in</a> to generate an
                  advisory Groq AI narrative grounded in these verified totals.
                </p>
              )}
              {aiError && <p className="form-error" role="alert">{aiError}</p>}
              {narrative && (
                <div className="ai-result-box" role="status">
                  <p>{narrative.narrative}</p>
                  <ul>
                    {narrative.highlights.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                  <small>Generated by {narrative.provider} from verified database metrics only.</small>
                </div>
              )}
            </article>
          </>
        )}
      </section>
    </main>
  );
}
