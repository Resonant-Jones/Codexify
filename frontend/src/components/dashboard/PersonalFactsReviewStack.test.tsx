import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import PersonalFactsReviewStack from "./PersonalFactsReviewStack";
import type { UsePersonalFactsResult } from "@/features/settings/hooks/usePersonalFacts";

function makeReview(overrides: Partial<UsePersonalFactsResult> = {}): UsePersonalFactsResult {
  const candidate = (id: number) => ({
    confidenceLabel: "80% confidence",
    evidence: [],
    evidenceCount: 0,
    evidenceSummary: "No evidence trail loaded yet.",
    fact: { id, key: `favorite_${id}`, value: `Value ${id}`, status: "candidate", is_active: true, confidence: 0.8 },
    reviewPosture: "Review required.",
    runtimePosture: "Quarantined only.",
  });
  return {
    approveCandidate: vi.fn().mockResolvedValue(true),
    amendVerified: vi.fn().mockResolvedValue(true),
    busyFactId: null,
    candidateQueueAvailable: true,
    candidates: [candidate(1), candidate(2)] as UsePersonalFactsResult["candidates"],
    deleteCandidate: vi.fn().mockResolvedValue(true),
    disputeCandidate: vi.fn().mockResolvedValue(true),
    editThenApproveCandidate: vi.fn().mockResolvedValue(true),
    error: null,
    hasLoaded: true,
    history: [],
    loading: false,
    reload: vi.fn().mockResolvedValue(undefined),
    retireVerified: vi.fn().mockResolvedValue(true),
    quarantinedCount: 2,
    runtimePolicySummary: "Quarantined until approved.",
    verified: [],
    verifiedCount: 0,
    ...overrides,
  };
}

describe("Feed personal facts stack", () => {
  it("stays hidden without pending candidates and keeps details collapsed by default", () => {
    const empty = makeReview({ candidates: [], quarantinedCount: 0 });
    const { rerender } = render(<PersonalFactsReviewStack review={empty} onOpenLibrary={vi.fn()} />);
    expect(screen.queryByTestId("personal-facts-review-stack")).not.toBeInTheDocument();

    rerender(<PersonalFactsReviewStack review={makeReview()} onOpenLibrary={vi.fn()} />);
    expect(screen.getByText("2 candidates awaiting your decision")).toBeInTheDocument();
    expect(screen.queryByText("Value 1")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review 2 Personal Facts" })).toBeInTheDocument();
  });

  it("expands the stack, skips without a mutation, and submits one explicit approval", async () => {
    const review = makeReview();
    render(<PersonalFactsReviewStack review={review} onOpenLibrary={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Review 2 Personal Facts" }));
    expect(screen.getByText("Value 1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Skip to next candidate" }));
    expect(screen.getByText("Value 2")).toBeInTheDocument();
    expect(review.approveCandidate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(review.approveCandidate).toHaveBeenCalledWith(2));
  });

  it("allows a corrected value and separate negative review, never bulk approval", async () => {
    const review = makeReview();
    render(<PersonalFactsReviewStack review={review} onOpenLibrary={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Review 2 Personal Facts" }));
    fireEvent.click(screen.getByRole("button", { name: /Correct/ }));
    fireEvent.change(screen.getByRole("textbox", { name: "Corrected value" }), { target: { value: "Correct value" } });
    fireEvent.click(screen.getByRole("button", { name: "Save & approve" }));
    await waitFor(() => expect(review.editThenApproveCandidate).toHaveBeenCalledWith(1, "Correct value", undefined));
    fireEvent.click(screen.getByRole("button", { name: "Not accurate" }));
    await waitFor(() => expect(review.disputeCandidate).toHaveBeenCalledWith(1));
  });

  it("opens the full Library review via the destination callback", () => {
    const open = vi.fn();
    render(<PersonalFactsReviewStack review={makeReview()} onOpenLibrary={open} />);
    fireEvent.click(screen.getByRole("button", { name: "Open all Personal Facts in Library" }));
    expect(open).toHaveBeenCalledTimes(1);
  });

  it("shows an unavailable queue and retry without presenting an unconfirmed zero or stale review controls", () => {
    const review = makeReview({ candidateQueueAvailable: false, quarantinedCount: 0, error: "Candidate read failed" });
    render(<PersonalFactsReviewStack review={review} onOpenLibrary={vi.fn()} />);
    expect(screen.getByText("Review queue unavailable")).toBeInTheDocument();
    expect(screen.queryByText("0 candidates awaiting your decision")).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Candidate read failed");
    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(review.reload).toHaveBeenCalledTimes(1);
  });
});
