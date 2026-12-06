import { FormEvent, useEffect, useState } from "react";

import { ApiError, apiRequest } from "../../lib/api-client";
import type { AuthState } from "../auth/auth-service";
import {
  summarizeNeedWithAi,
  type NeedSummaryResponse,
} from "../../services/middleware-api";

type SchoolNeed = {
  id: string;
  title: string;
  description: string;
  category: string;
  quantity_requested: number;
  quantity_fulfilled: number;
  condition: string;
  urgency: string;
  priority: string;
  intended_use: string;
  city: string;
  region: string;
  status: "draft" | "published" | "paused" | "closed";
};

const emptyNeedForm = {
  title: "",
  description: "",
  category: "textbooks",
  quantity_requested: "10",
  condition: "good",
  urgency: "medium",
  priority: "medium",
  intended_use: "",
  city: "",
  region: "",
};

export function SchoolNeedsWorkspace({ auth }: { auth: AuthState }) {
  const [needs, setNeeds] = useState<SchoolNeed[]>([]);
  const [form, setForm] = useState(emptyNeedForm);
  const [aiPreview, setAiPreview] = useState<NeedSummaryResponse | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load(): Promise<void> {
    setLoading(true);
    try {
      setNeeds(
        await apiRequest<SchoolNeed[]>("/api/needs/school/mine", {}, auth.accessToken),
      );
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 404) {
        setNeeds([]);
      } else {
        setError(
          requestError instanceof ApiError
            ? requestError.message
            : "Unable to load school needs.",
        );
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [auth.accessToken]);

  async function previewAiSummary(): Promise<void> {
    if (form.title.trim().length < 2 || form.description.trim().length < 5) {
      setError("Enter a title and short description before requesting an AI summary.");
      return;
    }
    setAiBusy(true);
    setError(null);
    try {
      const result = await summarizeNeedWithAi(
        {
          title: form.title,
          description: form.description,
          category: form.category || null,
          quantity: Number(form.quantity_requested) || null,
        },
        auth.accessToken,
      );
      setAiPreview(result);
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Groq AI summary is unavailable. You can still submit manually.",
      );
    } finally {
      setAiBusy(false);
    }
  }

  async function createNeed(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<SchoolNeed>(
        "/api/needs",
        {
          method: "POST",
          body: JSON.stringify({
            ...form,
            quantity_requested: Number(form.quantity_requested),
          }),
        },
        auth.accessToken,
      );
      setForm(emptyNeedForm);
      setAiPreview(null);
      setNotice("School need saved as draft.");
      await load();
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to create school need.",
      );
    }
  }

  async function publishNeed(needId: string): Promise<void> {
    setBusyId(needId);
    setError(null);
    setNotice(null);
    try {
      await apiRequest<SchoolNeed>(
        `/api/needs/${needId}/publish`,
        { method: "POST" },
        auth.accessToken,
      );
      setNotice("Need published to verified discovery.");
      await load();
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Only verified schools can publish needs.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function generateMatches(needId: string): Promise<void> {
    setBusyId(needId);
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<Array<{ id: string }>>(
        `/api/matches/generate/${needId}`,
        { method: "POST" },
        auth.accessToken,
      );
      setNotice(
        created.length > 0
          ? `Found ${created.length} compatible donor match${created.length === 1 ? "" : "es"}.`
          : "No compatible donor listings found yet.",
      );
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to generate matches for this need.",
      );
    } finally {
      setBusyId(null);
    }
  }

  if (loading) {
    return <article className="dashboard-card">Loading school needs…</article>;
  }

  return (
    <article className="dashboard-card school-needs-workspace">
      <span className="card-kicker">School needs</span>
      <h2>Request educational resources</h2>
      <p>
        Create school-level requests without student PII. Publish verified needs and run
        matching against active donations.
      </p>
      {error && <p className="form-error" role="alert">{error}</p>}
      {notice && <p className="notice success" role="status">{notice}</p>}

      <form className="onboarding-form" onSubmit={createNeed}>
        <input
          required
          minLength={2}
          placeholder="Need title (e.g., Grade 8 Science Textbooks)"
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
        />
        <textarea
          required
          minLength={10}
          placeholder="Describe the classroom need (avoid student names or contact info)"
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
        <div className="form-row">
          <input
            required
            placeholder="Category (e.g., textbooks)"
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
          />
          <input
            required
            min="1"
            type="number"
            placeholder="Quantity requested"
            value={form.quantity_requested}
            onChange={(e) => setForm({ ...form, quantity_requested: e.target.value })}
          />
        </div>
        <div className="form-row">
          <input
            required
            placeholder="Minimum condition (e.g., good)"
            value={form.condition}
            onChange={(e) => setForm({ ...form, condition: e.target.value })}
          />
          <select
            aria-label="Urgency"
            value={form.urgency}
            onChange={(e) => setForm({ ...form, urgency: e.target.value })}
          >
            <option value="low">Low urgency</option>
            <option value="medium">Medium urgency</option>
            <option value="high">High urgency</option>
          </select>
        </div>
        <input
          required
          minLength={2}
          placeholder="Intended classroom use"
          value={form.intended_use}
          onChange={(e) => setForm({ ...form, intended_use: e.target.value })}
        />
        <div className="form-row">
          <input
            required
            placeholder="City"
            value={form.city}
            onChange={(e) => setForm({ ...form, city: e.target.value })}
          />
          <input
            required
            placeholder="Region"
            value={form.region}
            onChange={(e) => setForm({ ...form, region: e.target.value })}
          />
        </div>
        <div className="ai-actions-row">
          <button
            className="outline-button"
            type="button"
            disabled={aiBusy}
            onClick={() => void previewAiSummary()}
          >
            {aiBusy ? "Summarizing…" : "Preview AI Donor Summary"}
          </button>
          <button className="primary-button" type="submit">
            Save draft need
          </button>
        </div>
      </form>

      {aiPreview && (
        <div className="ai-result-box" role="status">
          <strong>Advisory Groq Summary ({aiPreview.urgency_hint} urgency)</strong>
          <p>{aiPreview.summary}</p>
          <ul>
            {aiPreview.key_points.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </div>
      )}

      <h3 className="workspace-subheading">Your school needs</h3>
      <div className="donation-list">
        {needs.length === 0 && <p>No needs created yet.</p>}
        {needs.map((need) => (
          <div className="donation-item" key={need.id}>
            <div>
              <strong>{need.title}</strong>
              <span>
                {need.category} · {need.quantity_fulfilled}/{need.quantity_requested} fulfilled ·{" "}
                {need.status}
              </span>
            </div>
            <div className="match-actions">
              {need.status === "draft" && (
                <button
                  className="primary-button"
                  type="button"
                  disabled={busyId === need.id}
                  onClick={() => void publishNeed(need.id)}
                >
                  Publish
                </button>
              )}
              {need.status === "published" && (
                <button
                  className="outline-button"
                  type="button"
                  disabled={busyId === need.id}
                  onClick={() => void generateMatches(need.id)}
                >
                  Find matches
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </article>
  );
}
