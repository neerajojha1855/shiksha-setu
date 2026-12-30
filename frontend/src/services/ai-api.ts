import { apiRequest } from "../lib/api-client";

export type AIHealthResponse = {
  available: boolean;
  provider: string;
  model: string;
  detail: string | null;
};

export type AILanguage = "auto" | "en" | "hi" | "hinglish";

export type ExtractedRequirement = {
  category: string;
  item: string;
  quantity: number | null;
  grade_levels: number[];
  additional_information_required: string[];
};

export type NeedExtractionResponse = {
  school_type: string | null;
  state: string | null;
  requirements: ExtractedRequirement[];
  requires_human_confirmation: boolean;
  provider: string;
};

export type ExtractedDonationItem = {
  category: string;
  item: string;
  quantity: number | null;
  condition: string | null;
  missing_details: string[];
};

export type DonationExtractionResponse = {
  items: ExtractedDonationItem[];
  geographic_preference: string | null;
  girls_education_focus: boolean;
  requires_human_confirmation: boolean;
  provider: string;
};

export type ConciergeResponse = {
  intent: string;
  reply: string;
  suggested_actions: string[];
  requires_human_confirmation: boolean;
  provider: string;
};

export function fetchAiHealth(): Promise<AIHealthResponse> {
  return apiRequest<AIHealthResponse>("/api/ai/health");
}

export function extractNeedsWithAi(
  prompt: string,
  language: AILanguage,
): Promise<NeedExtractionResponse> {
  return apiRequest<NeedExtractionResponse>("/api/ai/extract-needs", {
    method: "POST",
    body: JSON.stringify({ prompt, language }),
  });
}

export function extractDonationWithAi(
  prompt: string,
  language: AILanguage,
): Promise<DonationExtractionResponse> {
  return apiRequest<DonationExtractionResponse>("/api/ai/extract-donation", {
    method: "POST",
    body: JSON.stringify({ prompt, language }),
  });
}

export function askSetuConcierge(
  message: string,
  language: AILanguage,
  roleHint: "guest" | "school" | "donor" | "volunteer" | "administrator" = "guest",
): Promise<ConciergeResponse> {
  return apiRequest<ConciergeResponse>("/api/ai/concierge", {
    method: "POST",
    body: JSON.stringify({ message, language, role_hint: roleHint }),
  });
}
