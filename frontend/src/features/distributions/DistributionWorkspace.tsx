import { ChangeEvent, FormEvent, useEffect, useState } from "react";

import { ApiError, apiRequest } from "../../lib/api-client";
import type { AuthState, UserRole } from "../auth/auth-service";

type Distribution = {
  id: string;
  quantity: number;
  received_quantity: number | null;
  receipt_note: string | null;
  status: string;
};

type Evidence = {
  id: string;
  secure_url: string;
  review_status: "pending" | "approved" | "rejected";
  review_reason: string | null;
};

export function DistributionWorkspace({ auth, role }: { auth: AuthState; role: UserRole }) {
  const [distributions, setDistributions] = useState<Distribution[]>([]);
  const [evidence, setEvidence] = useState<Record<string, Evidence[]>>({});
  const [receiptQuantities, setReceiptQuantities] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load(): Promise<void> {
    setError(null);
    try {
      const next = await apiRequest<Distribution[]>("/api/distributions/mine", {}, auth.accessToken);
      setDistributions(next);
      const evidenceEntries = await Promise.all(next.map(async (distribution) => [
        distribution.id,
        await apiRequest<Evidence[]>(`/api/distributions/${distribution.id}/evidence`, {}, auth.accessToken),
      ] as const));
      setEvidence(Object.fromEntries(evidenceEntries));
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Unable to load distributions.");
    }
  }

  useEffect(() => { void load(); }, [auth.accessToken]);

  async function transition(id: string, action: "dispatch" | "mark-delivered" | "verify" | "cancel"): Promise<void> {
    setBusyId(id);
    setError(null);
    try {
      await apiRequest<Distribution>(`/api/distributions/${id}/${action}`, { method: "POST" }, auth.accessToken);
      setNotice("Distribution status updated.");
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Unable to update distribution.");
    } finally {
      setBusyId(null);
    }
  }

  async function confirmReceipt(event: FormEvent<HTMLFormElement>, id: string): Promise<void> {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusyId(id);
    setError(null);
    try {
      await apiRequest<Distribution>(`/api/distributions/${id}/confirm-receipt`, {
        method: "POST",
        body: JSON.stringify({
          received_quantity: Number(form.get("received_quantity")),
          receipt_note: String(form.get("receipt_note") ?? "") || null,
        }),
      }, auth.accessToken);
      setNotice("Receipt confirmed for administrator review.");
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Unable to confirm receipt.");
    } finally {
      setBusyId(null);
    }
  }

  async function uploadEvidence(event: ChangeEvent<HTMLInputElement>, id: string): Promise<void> {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setBusyId(id);
    setError(null);
    try {
      await apiRequest<Evidence>(`/api/distributions/${id}/evidence`, {
        method: "POST",
        body,
      }, auth.accessToken);
      setNotice("Evidence uploaded for administrator review.");
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Unable to upload evidence.");
    } finally {
      setBusyId(null);
    }
  }

  async function reviewEvidence(
    distributionId: string,
    evidenceId: string,
    status: "approved" | "rejected",
  ): Promise<void> {
    setBusyId(evidenceId);
    setError(null);
    try {
      await apiRequest<Evidence>(
        `/api/distributions/${distributionId}/evidence/${evidenceId}/review`,
        { method: "POST", body: JSON.stringify({ status }) },
        auth.accessToken,
      );
      setNotice(`Evidence ${status}.`);
      await load();
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Unable to review evidence.");
    } finally {
      setBusyId(null);
    }
  }

  const title = role === "administrator"
    ? "Review receipt evidence"
    : role === "school"
      ? "Confirm received resources"
      : "Coordinate distributions";

  return (
    <article className="dashboard-card distribution-workspace">
      <span className="card-kicker">Distribution and receipt</span>
      <h2>{title}</h2>
      <p>Only administrator-verified distributions count as completed impact.</p>
      {error && <p className="form-error" role="alert">{error}</p>}
      {notice && <p className="notice success" role="status">{notice}</p>}
      {distributions.length === 0 && <p>No distributions are ready for this workspace.</p>}
      <div className="distribution-list">
        {distributions.map((distribution) => (
          <div className="distribution-item" key={distribution.id}>
            <div>
              <strong>{distribution.quantity} items · {distribution.status.replace(/_/g, " ")}</strong>
              {distribution.received_quantity !== null && (
                <span>Received: {distribution.received_quantity} of {distribution.quantity}</span>
              )}
              {distribution.receipt_note && <p>{distribution.receipt_note}</p>}
            </div>
            <div className="distribution-actions">
              {role !== "administrator" && distribution.status === "reserved" && (
                <button className="primary-button" type="button" disabled={busyId === distribution.id} onClick={() => void transition(distribution.id, "dispatch")}>
                  Dispatch
                </button>
              )}
              {role !== "administrator" && distribution.status === "in_transit" && (
                <button className="primary-button" type="button" disabled={busyId === distribution.id} onClick={() => void transition(distribution.id, "mark-delivered")}>
                  Mark delivered
                </button>
              )}
              {role === "school" && distribution.status === "delivered_pending_confirmation" && (
                <form className="receipt-form" onSubmit={(event) => void confirmReceipt(event, distribution.id)}>
                  <input
                    name="received_quantity"
                    type="number"
                    min="0"
                    max={distribution.quantity}
                    required
                    value={receiptQuantities[distribution.id] ?? String(distribution.quantity)}
                    onChange={(event) => setReceiptQuantities((current) => ({ ...current, [distribution.id]: event.target.value }))}
                    aria-label="Received quantity"
                  />
                  <input name="receipt_note" placeholder="Receipt note (optional)" aria-label="Receipt note" />
                  <button className="primary-button" type="submit" disabled={busyId === distribution.id}>Confirm receipt</button>
                </form>
              )}
              {role === "administrator" && distribution.status === "received" && (
                <button className="primary-button" type="button" disabled={busyId === distribution.id} onClick={() => void transition(distribution.id, "verify")}>
                  Verify delivery
                </button>
              )}
              {role !== "administrator" && ["reserved", "in_transit"].includes(distribution.status) && (
                <button className="outline-button" type="button" disabled={busyId === distribution.id} onClick={() => void transition(distribution.id, "cancel")}>
                  Cancel
                </button>
              )}
              {role !== "administrator" && !["cancelled", "rejected", "verified"].includes(distribution.status) && (
                <label className="image-upload-label">
                  Upload evidence
                  <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => void uploadEvidence(event, distribution.id)} />
                </label>
              )}
            </div>
            {(evidence[distribution.id] ?? []).length > 0 && (
              <div className="distribution-evidence">
                {(evidence[distribution.id] ?? []).map((item) => (
                  <div className="evidence-item" key={item.id}>
                    <a href={item.secure_url} target="_blank" rel="noreferrer">View evidence</a>
                    <span>{item.review_status}</span>
                    {role === "administrator" && item.review_status === "pending" && (
                      <>
                        <button className="text-button" type="button" disabled={busyId === item.id} onClick={() => void reviewEvidence(distribution.id, item.id, "approved")}>Approve</button>
                        <button className="text-button" type="button" disabled={busyId === item.id} onClick={() => void reviewEvidence(distribution.id, item.id, "rejected")}>Reject</button>
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </article>
  );
}
