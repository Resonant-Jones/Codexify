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

const nonCandidates = Array.from({ length: 100 }, (_, index) => ({
  ...facts[0],
  id: index + 100,
  status: "verified",
  updated_at: new Date(2026, 11, 20).toISOString(),
}));

describe("bounded Feed Personal Facts reader", () => {
  beforeEach(() => {
    apiState.get.mockReset().mockImplementation(async (path: string) => {
      if (path === "/api/personal-facts") return { data: { facts: nonCandidates } };
      if (path === "/api/personal-facts/candidates") return { data: { ok: true, facts: facts.slice().reverse().slice(0, 4), total: facts.length } };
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
    expect(apiState.get).toHaveBeenCalledWith("/api/personal-facts/candidates", {
      params: { status: "candidate", limit: 4, offset: 0 },
    });
    expect(apiState.get.mock.calls.some(([path]) => path === "/api/personal-facts")).toBe(false);
    const detailCalls = apiState.get.mock.calls.map(([path]) => path).filter((path) => /^\/api\/personal-facts\/\d+$/.test(path));
    expect(detailCalls).toHaveLength(4);
    expect(apiState.get.mock.calls.some(([path]) => String(path).endsWith("/revisions"))).toBe(false);
  });

  it("returns an older pending candidate even when 100 newer facts are already resolved", async () => {
    apiState.get.mockImplementation(async (path: string) => {
      if (path === "/api/personal-facts") return { data: { facts: nonCandidates } };
      if (path === "/api/personal-facts/candidates") return { data: { ok: true, facts: [facts[0]], total: 1 } };
      if (path === "/api/personal-facts/1") return { data: { fact: facts[0], evidence: [] } };
      throw new Error(`Unexpected fetch: ${path}`);
    });
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    expect(result.current.quarantinedCount).toBe(1);
    expect(result.current.candidates.map((candidate) => candidate.fact.id)).toEqual([1]);
  });

  it("refreshes the candidate page and total after review, including an authoritative empty queue", async () => {
    let pending = true;
    apiState.get.mockImplementation(async (path: string) => {
      if (path === "/api/personal-facts/candidates") return { data: { ok: true, facts: pending ? [facts[0]] : [], total: pending ? 1 : 0 } };
      if (path === "/api/personal-facts/1") return { data: { fact: facts[0], evidence: [] } };
      throw new Error(`Unexpected fetch: ${path}`);
    });
    apiState.post.mockImplementation(async () => {
      pending = false;
      return { data: { ok: true, fact: { ...facts[0], status: "verified" } } };
    });
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.quarantinedCount).toBe(1));
    await act(async () => { expect(await result.current.approveCandidate(1)).toBe(true); });
    expect(result.current.quarantinedCount).toBe(0);
    expect(result.current.candidates).toEqual([]);
    expect(result.current.candidateQueueAvailable).toBe(true);
    await act(async () => { await result.current.reload(); });
    expect(result.current.quarantinedCount).toBe(0);
  });

  it("does not confirm an empty queue when the candidate request fails or lacks its total", async () => {
    apiState.get.mockRejectedValueOnce(new Error("Candidate read failed"));
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.hasLoaded).toBe(true));
    expect(result.current.candidateQueueAvailable).toBe(false);
    expect(result.current.error).toMatch(/candidate read failed/i);
    apiState.get.mockResolvedValueOnce({ data: { ok: true, facts: [] } });
    await act(async () => { await result.current.reload(); });
    expect(result.current.candidateQueueAvailable).toBe(false);
    expect(result.current.error).toBeTruthy();
  });

  it("invalidates the queue after a successful mutation if its refresh fails", async () => {
    const { result } = renderHook(() => usePersonalFacts({ feedPreview: true }));
    await waitFor(() => expect(result.current.candidateQueueAvailable).toBe(true));
    apiState.post.mockResolvedValue({ data: { ok: true, fact: { ...facts[5], status: "verified" } } });
    apiState.get.mockRejectedValueOnce(new Error("Refresh failed"));
    await act(async () => { expect(await result.current.approveCandidate(6)).toBe(true); });
    expect(result.current.candidateQueueAvailable).toBe(false);
    expect(result.current.error).toBe("Refresh failed");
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
