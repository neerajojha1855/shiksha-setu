import { FormEvent, useEffect, useState } from "react";

import logo from "../../assets/image/logo.png";
import { ApiError } from "../../lib/api-client";
import {
  askSetuConcierge,
  extractDonationWithAi,
  extractNeedsWithAi,
  fetchAiHealth,
  type AIHealthResponse,
  type AILanguage,
  type ConciergeResponse,
  type DonationExtractionResponse,
  type NeedExtractionResponse,
} from "../../services/ai-api";

type Mode = "needs" | "donation" | "concierge";

export function AskSetuPage() {
  const [mode, setMode] = useState<Mode>("needs");
  const [language, setLanguage] = useState<AILanguage>("auto");
  const [prompt, setPrompt] = useState("");
  const [health, setHealth] = useState<AIHealthResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);

  const [needResult, setNeedResult] = useState<NeedExtractionResponse | null>(null);
  const [donationResult, setDonationResult] = useState<DonationExtractionResponse | null>(null);
  const [conciergeResult, setConciergeResult] = useState<ConciergeResponse | null>(null);

  useEffect(() => {
    fetchAiHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setConfirmed(false);
    setNeedResult(null);
    setDonationResult(null);
    setConciergeResult(null);

    try {
      if (mode === "needs") {
        setNeedResult(await extractNeedsWithAi(prompt, language));
      } else if (mode === "donation") {
        setDonationResult(await extractDonationWithAi(prompt, language));
      } else {
        setConciergeResult(await askSetuConcierge(prompt, language));
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Shiksha AI is currently unavailable. Manual forms remain operational.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="dashboard-page">
      <header className="dashboard-header">
        <div className="brand-lockup">
          <span className="brand-mark">
            <img src={logo} alt="Shiksha Setu logo" />
          </span>
          <span>Shiksha Setu · Ask Setu AI</span>
        </div>
        <div className="header-nav">
          {health && (
            <span
              className={`ai-status-pill ${health.available ? "ai-online" : "ai-offline"}`}
              title={health.detail ?? undefined}
            >
              {health.provider}: {health.available ? health.model : "unavailable"}
            </span>
          )}
          <a className="outline-button" href="/">
            Home
          </a>
        </div>
      </header>

      <section className="dashboard-content">
        <p className="eyebrow">Advisory AI Concierge (EN · HI · Hinglish)</p>
        <h1>Draft school needs or donations in plain language.</h1>
        <p className="dashboard-intro">
          Shiksha AI structures your request for review. Nothing is saved or allocated without
          your explicit confirmation.
        </p>

        <div className="ask-setu-tabs" role="tablist" aria-label="AI assistant modes">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "needs"}
            className={mode === "needs" ? "primary-button" : "outline-button"}
            onClick={() => setMode("needs")}
          >
            Extract School Needs
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "donation"}
            className={mode === "donation" ? "primary-button" : "outline-button"}
            onClick={() => setMode("donation")}
          >
            Extract Donation
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "concierge"}
            className={mode === "concierge" ? "primary-button" : "outline-button"}
            onClick={() => setMode("concierge")}
          >
            Setu Concierge
          </button>
        </div>

        <article className="dashboard-card">
          <form className="onboarding-form" onSubmit={handleSubmit}>
            <div className="ai-actions-row">
              <label className="ai-select-label">
                Language
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as AILanguage)}
                >
                  <option value="auto">Auto-detect</option>
                  <option value="en">English</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                  <option value="hinglish">Hinglish</option>
                </select>
              </label>
            </div>
            <textarea
              required
              minLength={5}
              rows={4}
              placeholder={
                mode === "needs"
                  ? "e.g., We are a government middle school in MP needing 80 notebooks and Class 6-8 math textbooks."
                  : mode === "donation"
                    ? "e.g., I have 150 unused notebooks and 20 school bags for girls' schools near Gwalior."
                    : "Ask how to verify a school, donate resources, or explore Setu Shakti."
              }
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
            />
            <button className="primary-button" type="submit" disabled={busy}>
              {busy ? "Processing…" : "Generate Advisory Draft"}
            </button>
          </form>

          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}

          {needResult && (
            <div className="ai-draft-card" role="status">
              <strong>
                Structured Need Draft ({needResult.provider})
                {needResult.school_type ? ` · ${needResult.school_type}` : ""}
                {needResult.state ? ` · ${needResult.state}` : ""}
              </strong>
              {needResult.requirements.length === 0 ? (
                <p>No structured requirements were extracted. Try adding item names and quantities.</p>
              ) : (
                <ul>
                  {needResult.requirements.map((req, idx) => (
                    <li key={idx}>
                      <strong>{req.item}</strong> ({req.category}) —{" "}
                      {req.quantity !== null ? `${req.quantity} units` : "Quantity needed"}
                      {req.additional_information_required.length > 0 &&
                        ` · Missing: ${req.additional_information_required.join(", ")}`}
                    </li>
                  ))}
                </ul>
              )}
              <button
                type="button"
                className="primary-button"
                disabled={confirmed}
                onClick={() => setConfirmed(true)}
              >
                {confirmed ? "Draft Confirmed ✓" : "Confirm Draft"}
              </button>
            </div>
          )}

          {donationResult && (
            <div className="ai-draft-card" role="status">
              <strong>
                Structured Donation Draft ({donationResult.provider})
                {donationResult.geographic_preference
                  ? ` · ${donationResult.geographic_preference}`
                  : ""}
              </strong>
              {donationResult.items.length === 0 ? (
                <p>No structured donation items were extracted. Try adding item names and quantities.</p>
              ) : (
                <ul>
                  {donationResult.items.map((item, idx) => (
                    <li key={idx}>
                      <strong>{item.item}</strong> ({item.category}) —{" "}
                      {item.quantity !== null ? `${item.quantity} units` : "Quantity needed"}
                      {item.condition ? ` · ${item.condition}` : ""}
                    </li>
                  ))}
                </ul>
              )}
              <button
                type="button"
                className="primary-button"
                disabled={confirmed}
                onClick={() => setConfirmed(true)}
              >
                {confirmed ? "Draft Confirmed ✓" : "Confirm Draft"}
              </button>
            </div>
          )}

          {conciergeResult && (
            <div className="ai-draft-card" role="status">
              <strong>
                Setu Coordinator ({conciergeResult.intent} · {conciergeResult.provider})
              </strong>
              <p>{conciergeResult.reply}</p>
              {conciergeResult.suggested_actions.length > 0 && (
                <ul>
                  {conciergeResult.suggested_actions.map((act, idx) => (
                    <li key={idx}>{act}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </article>
      </section>
    </main>
  );
}
