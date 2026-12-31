import type {
  ApiErrorBody,
  BudgetEstimateRequest,
  BudgetSummary,
  CatalogResponse,
  DispatchRequest,
  DispatchResponse,
  EnrichRequest,
  ExperienceInput,
  ExperienceListResponse,
  ExperienceRateRequest,
  ExperienceRateResponse,
  ExperienceReceipt,
  FieldObservationInput,
  FieldObservationReceipt,
  FieldPulseSummary,
  HealthResponse,
  ObservationType,
  OrchestrateRequest,
  OrchestrateResponse,
  PlanChatRequest,
  PlanChatResponse,
  PlanResponse,
  PreferenceMemoryItem,
  PreferenceMemoryListResponse,
  PushRequest,
  PushResponse,
  RawPostInput,
  RecalculateRequest,
  RoutePlan,
  RoutePlanRequest,
  SceneResponse,
  ShareCardCreateInput,
  ShareCardPublicView,
  TimelineSummaryResponse,
  Venue,
} from "../types/api";

export class ApiClientError extends Error {
  status: number;
  code: string;
  fields: string[];
  retryable: boolean;

  constructor(
    status: number,
    code: string,
    message: string,
    fields: string[] = [],
    retryable = false
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryable = retryable;
  }
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers ?? {});
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!resp.ok) {
    let parsed: ApiErrorBody | null = null;
    try {
      parsed = (await resp.json()) as ApiErrorBody;
    } catch {
      parsed = null;
    }
    const err = parsed?.error;
    throw new ApiClientError(
      resp.status,
      err?.code ?? `HTTP_${resp.status}`,
      err?.message ?? `请求失败（HTTP ${resp.status}）`,
      err?.fields ?? [],
      Boolean(err?.retryable)
    );
  }

  return (await resp.json()) as T;
}

export const apiClient = {
  orchestrateIntent(
    payload: OrchestrateRequest,
    signal?: AbortSignal
  ): Promise<OrchestrateResponse> {
    return requestJson<OrchestrateResponse>("/api/v1/intent/orchestrate", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
  },

  verifyAndBuild(
    payload: RawPostInput,
    signal?: AbortSignal
  ): Promise<PlanResponse> {
    return requestJson<PlanResponse>("/api/v1/plan/verify-and-build", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
  },

  recalculate(
    payload: RecalculateRequest,
    signal?: AbortSignal
  ): Promise<PlanResponse> {
    return requestJson<PlanResponse>("/api/v1/plan/recalculate", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
  },

  computeRoutePlan(payload: RoutePlanRequest): Promise<RoutePlan> {
    return requestJson<RoutePlan>("/api/v1/route/plan", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  estimateBudget(payload: BudgetEstimateRequest): Promise<BudgetSummary> {
    return requestJson<BudgetSummary>("/api/v1/budget/estimate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  chatWithPlan(payload: PlanChatRequest): Promise<PlanChatResponse> {
    return requestJson<PlanChatResponse>("/api/v1/plan/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listMemories(): Promise<PreferenceMemoryListResponse> {
    return requestJson<PreferenceMemoryListResponse>("/api/v1/memory/preferences");
  },

  addMemory(payload: {
    content: string;
    category?: string;
    weight?: number;
  }): Promise<PreferenceMemoryItem> {
    return requestJson<PreferenceMemoryItem>("/api/v1/memory/preferences", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteMemory(memoryId: string): Promise<{ deleted: number }> {
    return requestJson<{ deleted: number }>(
      `/api/v1/memory/preferences/${encodeURIComponent(memoryId)}`,
      { method: "DELETE" }
    );
  },

  clearMemories(): Promise<{ deleted: number }> {
    return requestJson<{ deleted: number }>("/api/v1/memory/preferences", {
      method: "DELETE",
    });
  },

  getTimelineSummary(months = 12): Promise<TimelineSummaryResponse> {
    return requestJson<TimelineSummaryResponse>(
      `/api/v1/memory/timeline-summary?months=${encodeURIComponent(String(months))}`
    );
  },

  addMemoryEpisode(payload: {
    event_date: string;
    purpose: string;
    city?: string;
    target_company?: string | null;
    target_role?: string | null;
    arrival_hub?: string | null;
    estimated_budget?: number;
    reusable_lesson?: string | null;
  }): Promise<Record<string, unknown>> {
    return requestJson<Record<string, unknown>>("/api/v1/memory/episodes", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  enrich(
    payload: EnrichRequest,
    signal?: AbortSignal
  ): Promise<Record<string, unknown>> {
    return requestJson<Record<string, unknown>>("/api/v1/plan/enrich", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
  },

  pushPlan(payload: PushRequest): Promise<PushResponse> {
    return requestJson<PushResponse>("/api/v1/plan/push", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getPolicies(version?: string): Promise<CatalogResponse> {
    const query = version ? `?version=${encodeURIComponent(version)}` : "";
    return requestJson<CatalogResponse>(`/api/v1/policies/nanjing${query}`);
  },

  getVenueScenes(): Promise<SceneResponse> {
    return requestJson<SceneResponse>("/api/v1/venue/yunmicheng/scenes");
  },

  submitExperience(payload: ExperienceInput): Promise<
    ExperienceReceipt & {
      pii_checked?: boolean;
      pii_redacted?: boolean;
      message?: string;
    }
  > {
    return requestJson("/api/v1/experiences/submit", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  rateExperience(
    payload: ExperienceRateRequest
  ): Promise<ExperienceRateResponse> {
    return requestJson<ExperienceRateResponse>("/api/v1/experiences/rate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getExperiences(venue: Venue = "yunmicheng"): Promise<ExperienceListResponse> {
    return requestJson<ExperienceListResponse>(
      `/api/v1/experiences?venue=${encodeURIComponent(venue)}`
    );
  },

  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/api/v1/health");
  },

  dispatchRoute(
    payload: DispatchRequest,
    signal?: AbortSignal
  ): Promise<DispatchResponse> {
    return requestJson<DispatchResponse>("/api/v1/router/dispatch", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
  },

  getVenuePulse(
    venueId = "yunmicheng",
    spotId = "east_gate",
    obsType: ObservationType = "gate_access"
  ): Promise<FieldPulseSummary> {
    const q = new URLSearchParams({
      venue_id: venueId,
      spot_id: spotId,
      obs_type: obsType,
    });
    return requestJson<FieldPulseSummary>(`/api/v1/social/pulse?${q.toString()}`);
  },

  submitFieldObservation(
    payload: FieldObservationInput
  ): Promise<FieldObservationReceipt> {
    return requestJson<FieldObservationReceipt>("/api/v1/social/observations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  createShareCard(
    payload: ShareCardCreateInput
  ): Promise<ShareCardPublicView> {
    return requestJson<ShareCardPublicView>("/api/v1/social/share-cards", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getShareCard(shareId: string): Promise<ShareCardPublicView> {
    return requestJson<ShareCardPublicView>(
      `/api/v1/social/share-cards/${encodeURIComponent(shareId)}`
    );
  },

  respondShareCard(
    shareId: string,
    payload: {
      obs_value: string;
      wait_bucket?: "lt_5m" | "5_15m" | "15_30m" | "gt_30m" | null;
      visitor_type?: "general" | "with_invite" | "with_qr" | "other";
    }
  ): Promise<FieldObservationReceipt> {
    return requestJson<FieldObservationReceipt>(
      `/api/v1/social/share-cards/${encodeURIComponent(shareId)}/respond`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },
};
