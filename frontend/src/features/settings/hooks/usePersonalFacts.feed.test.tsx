import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiState = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/lib/api", () => ({ default: apiState }));

import usePersonalFacts from "./usePersonalFacts";

const facts = Array.from({ length: 6 }, (_, index) => ({
  id: index + 1,
  key: `preference_${index + 1}`,
  value: `value_${index + 1}`,
  status: "candidate",
  is_active: true,
  confidence: 0.8,
  updated_at: new Date(2026, 11, index + 1).toISOString(),
}));

describe("bounded Feed Personal Facts reader", () => {
  beforeEach(() => {
    apiState.get.mockReset().mockImplementation(async (path: string) => {
      if (path === "/api/personal-facts") return { data: { facts } };
      const match = path.match(/^\/api\/personal-facts\/(\d+)$/);
      if (match) return { data: { fact: facts.find((fact) => fact.id === Number(match[1])), evidence: [] } };
      throw new Error(`Unexpected fetch: ${path}`);
    });
    apiState.post.mockReset();
    apiState.patch.mockReset();
  });

  it("counts pending candidates while fetching only the latest four details and zero revisions", async () => {
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    expect(result.current.quarantinedCount).toBe(6);
    expect(result.current.candidates.map((candidate) => candidate.fact.id)).toEqual([6, 5, 4, 3]);
    const detailCalls = apiState.get.mock.calls.map(([path]) => path).filter((path) => /^\/api\/personal-facts\/\d+$/.test(path));
    expect(detailCalls).toHaveLength(4);
    expect(apiState.get.mock.calls.some(([path]) => String(path).endsWith("/revisions"))).toBe(false);
  });

  it("continues to use the complete personal facts reader outside Feed", async () => {
    apiState.get.mockImplementation(async (path: string) => {
      if (path === "/api/personal-facts") return { data: { facts: facts.slice(0, 1) } };
      if (path === "/api/personal-facts/1") return { data: { fact: facts[0], evidence: [] } };
      if (path === "/api/personal-facts/1/revisions") return { data: { revisions: [] } };
      throw new Error(`Unexpected fetch: ${path}`);
    });
    const { result } = renderHook(() => usePersonalFacts());
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    expect(result.current.candidates).toHaveLength(1);
    expect(apiState.get).toHaveBeenCalledWith("/api/personal-facts/1/revisions");
  });

  it("routes Feed decisions through guarded candidate endpoints, not legacy status patches", async () => {
    apiState.post.mockResolvedValue({ data: { ok: true, fact: { ...facts[5], status: "verified" } } });
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    await act(async () => {
      expect(await result.current.approveCandidate(6)).toBe(true);
      expect(await result.current.editThenApproveCandidate(6, "corrected", "user correction")).toBe(true);
      expect(await result.current.disputeCandidate(6)).toBe(true);
    });
    expect(apiState.post.mock.calls.map(([path]) => path)).toEqual([
      "/api/personal-facts/candidates/6/approve",
      "/api/personal-facts/candidates/6/approve",
      "/api/personal-facts/candidates/6/reject",
    ]);
    expect(apiState.post).toHaveBeenNthCalledWith(2, "/api/personal-facts/candidates/6/approve", {
      value: "corrected", reason: "user correction",
    });
    expect(apiState.patch).not.toHaveBeenCalled();
  });

  it("does not report approval success when the guarded server denies promotion", async () => {
    apiState.post.mockRejectedValue({
      response: { data: { detail: { error: "personal_fact_override_required", message: "This candidate requires explicit source review." } } },
    });
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    await act(async () => {
      expect(await result.current.approveCandidate(6)).toBe(false);
    });
    expect(result.current.error).toMatch(/explicit source review/);
  });
});
