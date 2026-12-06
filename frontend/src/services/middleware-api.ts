import { apiRequest } from "../lib/api-client";

export type AIHealthResponse = {
  available: boolean;
  provider: string;
  model: string;
  detail: string | null;
};

export type DonationClassificationRequest = {
  title: string;
  description?: string | null;
};

export type DonationClassificationResponse = {
  category: string;
  condition: string;
  confidence: number;
  rationale: string;
  provider: string;
};

export type NeedSummaryRequest = {
  title: string;
  description: string;
  category?: string | null;
  quantity?: number | null;
};

export type NeedSummaryResponse = {
  summary: string;
  key_points: string[];
  urgency_hint: string;
  provider: string;
};

export type MatchExplanationResponse = {
  match_id: string;
  score: number;
  explanation: string;
  highlights: string[];
  provider: string;
};

export type ImpactSummary = {
  listed_units: number;
  reserved_units: number;
  in_transit_units: number;
  received_unverified_units: number;
  verified_delivered_units: number;
  released_expired_units: number;
  verified_schools_served: number;
  active_needs_count: number;
  fulfillment_rate_percent: number;
};

export type ImpactSummaryNarrative = {
  narrative: string;
  highlights: string[];
  verified_delivered_units: number;
  provider: string;
};

export type ReservationSweepResponse = {
  released_count: number;
  released_units: number;
};

export function fetchAiHealth(): Promise<AIHealthResponse> {
  return apiRequest<AIHealthResponse>("/api/ai/health");
}

export function classifyDonationWithAi(
  payload: DonationClassificationRequest,
  accessToken: string,
): Promise<DonationClassificationResponse> {
  return apiRequest<DonationClassificationResponse>(
    "/api/ai/classify-donation",
    { method: "POST", body: JSON.stringify(payload) },
    accessToken,
  );
}

export function summarizeNeedWithAi(
  payload: NeedSummaryRequest,
  accessToken: string,
): Promise<NeedSummaryResponse> {
  return apiRequest<NeedSummaryResponse>(
    "/api/ai/summarize-need",
    { method: "POST", body: JSON.stringify(payload) },
    accessToken,
  );
}

export function explainMatchWithAi(
  matchId: string,
  accessToken: string,
): Promise<MatchExplanationResponse> {
  return apiRequest<MatchExplanationResponse>(
    "/api/ai/explain-match",
    { method: "POST", body: JSON.stringify({ match_id: matchId }) },
    accessToken,
  );
}

export function summarizeImpactWithAi(
  audience: "public" | "donor" | "school",
  accessToken: string,
): Promise<ImpactSummaryNarrative> {
  return apiRequest<ImpactSummaryNarrative>(
    "/api/ai/summarize-impact",
    { method: "POST", body: JSON.stringify({ audience }) },
    accessToken,
  );
}

export function fetchImpactSummary(): Promise<ImpactSummary> {
  return apiRequest<ImpactSummary>("/api/impact/summary");
}

export function sweepExpiredReservations(
  accessToken: string,
): Promise<ReservationSweepResponse> {
  return apiRequest<ReservationSweepResponse>(
    "/api/reservations/sweep-expired",
    { method: "POST" },
    accessToken,
  );
}
