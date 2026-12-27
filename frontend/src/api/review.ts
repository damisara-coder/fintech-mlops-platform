import { api } from "./client";
import { fromHumanReviewItem } from "./adapters";
import type { HumanReviewItemDto, ReviewResponseDto } from "./contracts";
import type { ReviewAction, Transaction } from "../types";

/** Contrat : décisions APPROVED / REJECTED / ESCALATED (l'interface utilise APPROVE / REJECT / ESCALATE). */
export const REVIEW_DECISION: Record<ReviewAction, "APPROVED" | "REJECTED" | "ESCALATED"> = {
  APPROVE: "APPROVED",
  REJECT: "REJECTED",
  ESCALATE: "ESCALATED",
};

/** GET /api/v1/transactions/human-review : file triée par incertitude décroissante. */
export async function fetchReviewQueue(): Promise<Transaction[]> {
  const { data } = await api.get<HumanReviewItemDto[]>("/api/v1/transactions/human-review");
  return (Array.isArray(data) ? data : []).map(fromHumanReviewItem);
}

/** POST /api/v1/transactions/{id}/review */
export async function submitReview(id: string, action: ReviewAction, comment: string) {
  const { data } = await api.post<ReviewResponseDto>(`/api/v1/transactions/${encodeURIComponent(id)}/review`, {
    decision: REVIEW_DECISION[action],
    comment,
  });
  return data;
}
