/**
 * 与 backend/app/schemas/*.py (v1.1 + v2.0 AI 意图路由/MCP/推送/面后评判) 1:1 对齐的 TypeScript 契约类型。
 */

export type Purpose = "interview" | "exam" | "hackathon" | "conference";
export type Venue = "yunmicheng" | "nanjing_south" | "tianlongsi";
export type Kind =
  | "housing_policy"
  | "subsidy_policy"
  | "shuttle_transit"
  | "commute_estimate"
  | "ad_lead"
  | "subjective_tip"
  | "venue_env";
export type Fact =
  | "verified"
  | "needs_check"
  | "conflict"
  | "expired"
  | "insufficient_info";
export type Fit = "applicable" | "not_applicable" | "conditional" | "unknown";
export type Ad = "none" | "suspected_ad" | "off_platform_lead";
export type Light = "green" | "yellow" | "red";
export type ProviderName =
  | "ok"
  | "degraded"
  | "unavailable"
  | "disabled"
  | "not_requested"
  | "refresh_required";
export type RefreshFeature = "route" | "weather";

export interface Eligibility {
  work: "job_search" | "onboarding" | "none" | null;
  first_visit: boolean | null;
  age_band: "under35" | "at35" | "over35" | null;
  degree: "below_college" | "college_plus" | "doctoral_student" | null;
  full_time: boolean | null;
  grad: "not_yet" | "within3" | "boundary" | "over3" | null;
  local_school: boolean | null;
  graduated_and_left: boolean | null;
  family_owns: boolean | null;
  family_rents: boolean | null;
  family_dorm: boolean | null;
  quota_year: number | null;
  applications: number | null;
  used_a: number | null;
  used_b: number | null;
}

export interface VisitContext {
  city: string;
  purpose: Purpose;
  arrival_at: string;
  event_at: string;
  boarding_at: string | null;
  destination: "yunmicheng" | null;
  arrival_hub: string | null;
  needs_lodging: boolean;
  check_in: string | null;
  days: number | null;
  tier: "A" | "B" | null;
  eligibility: Eligibility;
}

export interface RawPostInput {
  context: VisitContext;
  raw_post_text: string | null;
  source: "paste" | "demo";
  allow_remote_extract: boolean;
}

export interface ExtractedClaim {
  start: number;
  end: number;
  quote: string;
  subject: string;
  kind: Kind;
  predicate: string;
  polarity: "affirm" | "deny" | "warning" | "uncertain";
  value?: number | null;
  unit?: "day" | "time" | "CNY" | "CNY_month" | "minute" | null;
  scope:
    | "single"
    | "annual"
    | "continuous"
    | "daily"
    | "workday"
    | "historical"
    | "unspecified";
  origin?: string | null;
  destination?: string | null;
  mode?: "metro" | "transit" | "walk" | "shuttle" | null;
  time_limit?: string | null;
  conditions: string[];
}

export interface VerificationVerdict {
  claim_id: string;
  fact: Fact;
  fit: Fit;
  ad: Ad;
  light: Light;
  evidence: string[];
  reasons: string[];
  action: string;
}

export interface ProviderBundle {
  llm: ProviderName;
  route: ProviderName;
  weather: ProviderName;
}

export interface Card {
  id: string;
  code: string;
  title: string;
  detail: string;
  light: Light | null;
  claim_ids: string[];
  evidence: string[];
  action: string | null;
}

export interface StageCards {
  stay: Card[];
  travel: Card[];
  wear: Card[];
  avoid: Card[];
}

export interface ActionCardBundle {
  before_departure: StageCards;
  on_arrival: StageCards;
  interview_day: StageCards;
}

export interface PlanResponse {
  plan_ref: string;
  revision: number;
  ruleset_version: string;
  claims: ExtractedClaim[];
  verdicts: VerificationVerdict[];
  cards: ActionCardBundle;
  providers: ProviderBundle;
  coverage: "complete" | "partial" | "none";
  status: "ok" | "partial";
  extraction_invocations: number;
  llm_reused: boolean;
  refresh_required: RefreshFeature[];
}

export interface RecalculateRequest {
  plan_ref: string;
  base_revision: number;
  context: VisitContext;
}

export interface EnrichRequest {
  plan_ref: string;
  revision: number;
  context: VisitContext;
  features: RefreshFeature[];
}

// ===== v2.0 AI 意图路由 + 多 MCP 编排 + 推送 + 面后评判 =====

export interface OrchestrateRequest {
  user_message: string;
  override_context?: VisitContext | null;
  custom_post_text?: string | null;
  use_live_llm?: boolean;
  auto_fetch_community?: boolean;
  episode_id?: string | null;
}

export interface ParsedIntent {
  context: VisitContext;
  purpose: Purpose;
  arrival_hub: string | null;
  needs_lodging: boolean;
  hotel_self_booked: boolean;
  asks_food: boolean;
  asks_community: boolean;
  asks_policy: boolean;
  target_company?: string | null;
  target_role?: string | null;
  requested_city?: string;
  city_supported?: boolean;
  source: "llm" | "local";
  assumptions: string[];
}

export interface RoutingStep {
  step: string;
  label: string;
  status: "ok" | "degraded" | "unavailable" | string;
  duration_ms: number;
  detail: string;
}

export interface WeatherPoint {
  time?: string | null;
  temperature_2m?: number | null;
  apparent_temperature?: number | null;
  precipitation_probability?: number | null;
  weather_code?: number | null;
  description?: string | null;
}

export interface WeatherSnapshot {
  source: "open_meteo" | "amap" | "none" | string;
  status: string;
  temperature_2m: number | null;
  apparent_temperature: number | null;
  precipitation_probability: number | null;
  weather_code: number | null;
  description: string | null;
  time: string | null;
  hourly: WeatherPoint[];
  event: WeatherPoint | null;
}

export interface HotelPolicyTier {
  title: string;
  detail: string;
  evidence: string[];
  sources: { title: string; url: string | null }[];
}

export interface HotelPolicyAdvice {
  summary: string;
  tiers: HotelPolicyTier[];
}

export interface LocalHighlights {
  reputation: string;
  food: string[];
  lodging: string[];
  shuttle: {
    fit: string;
    detail: string;
    evidence: string[];
  };
  disclaimer: string;
}

export interface CommunityPost {
  id: string;
  platform: "小红书" | "牛客" | string;
  title: string;
  text: string;
  source_mode: "xhs_mcp_live" | "curated_snapshot" | string;
  label: string;
}

export interface KgSummary {
  node_count: number;
  edge_count: number;
  key_relations: string[];
}

export interface CompanyIntel {
  company_name: string;
  detected_from_query: boolean;
  industry: string;
  park_location: string;
  distance_to_yunmicheng_km: number | null;
  interview_focus: string[];
  reputation_notes: string[];
  gate_tips: string;
  source_mode: "company_mcp_live" | "curated_valley_directory" | string;
  sources: { title: string; url: string | null }[];
  disclaimer: string;
}

export interface RouteStation {
  id: string;
  name: string;
  kind: "hub" | "metro" | "transfer" | "shuttle_stop" | "destination" | string;
  line: string;
  km_from_start: number;
  km_to_dest: number;
  lat: number;
  lng: number;
  exit_hint: string;
  note: string;
}

export interface RouteLeg {
  from_name: string;
  to_name: string;
  mode: string;
  distance_km: number;
  duration_min: number;
  fare_cny: number;
}

export interface RoutePlan {
  origin_hub: string;
  destination: string;
  total_distance_km: number | null;
  service_radius_km: number | null;
  estimated_minutes: number | null;
  estimated_fare_cny: number | null;
  shuttle_active: boolean;
  shuttle_status_label: string;
  shuttle_window_hint: string;
  metro_line: string;
  stations: RouteStation[];
  legs: RouteLeg[];
}

export interface RoutePlanRequest {
  arrival_hub?: string | null;
  event_at: string;
  boarding_at?: string | null;
  destination?: string;
}

export interface WebSearchResult {
  title: string;
  url: string;
  site_name: string;
  snippet: string;
  category: "company_role" | "community_guide" | string;
  source: string;
}

export interface RolePrepBrief {
  headline: string;
  interview_format: string[];
  prep_methods: string[];
  pitfalls: string[];
  source_count: number;
  sources: { title: string; url: string | null }[];
}

export interface ClarificationOption {
  label: string;
  append_text: string;
  from_memory?: boolean;
}

export interface ClarificationPrompt {
  missing_slot: "company" | "role" | "lodging" | "city" | string;
  question: string;
  options: ClarificationOption[];
}

export interface RecalledMemory {
  episode_id: string;
  month_key: string;
  city: string;
  event_date: string;
  purpose: string;
  target_company: string | null;
  target_role: string | null;
  match_reason: string;
  reusable_lesson: string;
  episode_status?: string;
  applied_adjustment?: string;
}

export interface OrchestrateResponse {
  intent: ParsedIntent;
  routing_trace: RoutingStep[];
  weather_snapshot: WeatherSnapshot;
  hotel_policy_advice: HotelPolicyAdvice;
  local_highlights: LocalHighlights;
  community_posts: CommunityPost[];
  combined_post_text: string;
  hybrid_summary: string;
  plan: PlanResponse;
  kg_summary?: KgSummary | null;
  company_intel?: CompanyIntel | null;
  route_plan?: RoutePlan | null;
  web_intel?: WebSearchResult[];
  graph_nodes?: string[];
  role_prep_brief?: RolePrepBrief | null;
  recalled_memories?: RecalledMemory[];
  episode_id?: string | null;
  clarification?: ClarificationPrompt | null;
}

// ===== v3.1 赴面预算单 + 上下文伴随问答 + 偏好记忆 =====

export type BudgetCategory =
  | "intercity"
  | "local_transit"
  | "lodging"
  | "meals"
  | "contingency";

export interface BudgetItem {
  id: string;
  category: BudgetCategory;
  title: string;
  unit_price: number;
  quantity: number;
  amount: number;
  note: string;
  removable?: boolean;
}

export interface BudgetEstimateRequest {
  arrival_hub?: string | null;
  days: number;
  needs_lodging: boolean;
  use_youth_station: boolean;
  shuttle_active: boolean;
  purpose: string;
}

export interface BudgetSummary {
  total: number;
  use_youth_station: boolean;
  saving_with_youth_station: number;
  by_category: Record<string, number>;
  items: BudgetItem[];
  note: string;
}

export interface PlanChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface PlanChatRequest {
  message: string;
  plan_context: Record<string, unknown>;
  history?: PlanChatMessage[];
  use_live_llm?: boolean;
}

export interface PlanChatResponse {
  reply: string;
  source: "llm" | "local" | string;
  used_memories: string[];
  suggest_replan: boolean;
}

export interface PreferenceMemoryItem {
  memory_id: string;
  content: string;
  category: string;
  weight: number;
  updated_at: string;
}

export interface PreferenceMemoryListResponse {
  items: PreferenceMemoryItem[];
  decay_factor: number;
  threshold: number;
  top_k: number;
}

export interface MonthlyRecap {
  month: string;
  visit_count: number;
  companies: string[];
  roles: string[];
  purposes: string[];
  total_budget: number;
  highlight: string;
}

export interface TimelineSummaryResponse {
  total_visits: number;
  months_covered: number;
  monthly_recaps: MonthlyRecap[];
  top_preferences: string[];
  overall_summary: string;
  next_month_advice: string[];
}

export interface PushRequest {
  plan_ref: string;
  channel: "feishu" | "wecom" | "markdown_preview";
  webhook_url?: string | null;
}

export interface PushResponse {
  delivered: boolean;
  channel: string;
  message: string;
  markdown_card: string;
  ics_content: string;
}

export interface ExperienceRateRequest {
  venue: Venue;
  target_type: "post" | "shuttle" | "food" | "lodging";
  target_id: string;
  vote: "helpful" | "outdated_or_pitfall";
  comment?: string | null;
  consent: boolean;
  episode_id?: string | null;
}

export interface ExperienceRateResponse {
  rating_id: string;
  status: string;
  message: string;
}

// ===== 政策、实景与现场经验 =====

export interface PolicySource {
  kind: "official" | "editorial";
  title: string;
  url: string | null;
  published_on: string | null;
}

export interface CatalogRule {
  id: string;
  version: number;
  kind: "policy" | "transit" | "guide";
  sources: string[];
  start: string | null;
  until: string | null;
  status: "documented" | "expired" | "advice";
  all_of: string[];
  data: Record<string, unknown>;
}

export interface CatalogResponse {
  version: string;
  checked_on: string;
  sources: Record<string, PolicySource>;
  calendars: Record<
    string,
    {
      source: string;
      off: [string, string][];
      makeup: string[];
    }
  >;
  rules: CatalogRule[];
}

export interface SceneItem {
  id: string;
  venue: "yunmicheng";
  spot: string;
  asset_path: string;
  shot_at: string;
  credit: string;
  published_at: string;
}

export interface StationGuide {
  title: string;
  items: string[];
  evidence: string[];
}

export interface SceneResponse {
  scenes: SceneItem[];
  scene_status: "collected" | "not_collected";
  south_station: StationGuide;
}

export interface ExperienceInput {
  venue: Venue;
  observed_on: string;
  text: string;
  consent: boolean;
}

export interface PublicExperience {
  id: string;
  venue: Venue;
  observed_on: string;
  safe_text: string;
  reviewed_at: string;
}

export interface ExperienceReceipt {
  submission_id: string;
  status: "pending_review" | "verified" | "rejected";
  publicly_visible: boolean;
}

export interface ExperienceListResponse {
  items: PublicExperience[];
  my_submissions: ExperienceReceipt[];
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    fields?: string[];
    retryable?: boolean;
  };
}

export interface HealthResponse {
  status: "ok" | "degraded" | "unavailable";
  api?: string;
  sqlite?: string;
  catalog?: {
    state: string;
    version: string;
    rules: number;
  };
  providers?: Record<string, unknown>;
}

// ===== MVP v5 路由器、场点实况脉搏与隐私隔离群聊求证卡 =====

export type PrimaryRoute = "POLICY" | "EXPERIENCE" | "SOCIAL" | "GUIDE";
export type RouteModeHint = "auto" | "verify" | "policy" | "social" | "guide";
export type ObservationType =
  | "queue"
  | "shuttle_wait"
  | "gate_access"
  | "visitor_reg"
  | "canteen"
  | "lodging_exp";
export type ObservationStatus =
  | "reported"
  | "corroborated"
  | "disputed"
  | "confirmed"
  | "stale"
  | "revoked";

export interface FieldPulseSummary {
  venue_id: string;
  spot_id: string;
  obs_type: ObservationType;
  status: ObservationStatus;
  total_valid: number;
  independent_sources: number;
  leading_value: string | null;
  leading_count: number;
  dissent_count: number;
  breakdown: Record<string, number>;
  latest_observed_at: string | null;
  freshness_window_minutes: number;
  summary_text: string;
  disclaimer: string;
}

export interface RuleEvidenceItem {
  claim_id: string;
  quote: string;
  kind: string;
  fact: Fact;
  fit: Fit;
  ad: Ad;
  light: Light;
  reasons: string[];
  action: string;
  evidence: string[];
}

export interface DispatchRequest {
  user_message: string;
  quoted_post_text?: string | null;
  mode_hint?: RouteModeHint;
  decision_id?: string | null;
  override_context?: VisitContext | null;
  save_episode?: boolean;
  use_live_llm?: boolean;
  allow_external_search?: boolean;
}

export interface DispatchResponse {
  decision_id: string;
  input_revision: number;
  result_revision: number;
  ruleset_version: string;
  headline: string;
  direct_answer: string;
  route: {
    primary_route: PrimaryRoute;
    control_action: string;
    response_mode: string;
    capabilities: Record<string, string>;
    reasons: string[];
  };
  evidence: {
    l1_rules: RuleEvidenceItem[];
    l2_field_pulse: FieldPulseSummary[];
    l3_public_clues: {
      title: string;
      url: string;
      site_name: string;
      snippet: string;
      category: string;
      verified_official: boolean;
    }[];
    ad_warnings: string[];
  };
  policy_facts: {
    rule_id: string;
    title: string;
    status: string;
    summary: string;
    evidence: string[];
    sources: { title: string; url: string }[];
  }[];
  suggested_actions: string[];
  executed_nodes: string[];
  latency_ms: number;
  plan?: PlanResponse | null;
  route_plan?: RoutePlan | null;
}

export interface FieldObservationInput {
  venue_id?: string;
  spot_id?: string;
  obs_type: ObservationType;
  obs_value: string;
  wait_bucket?: "lt_5m" | "5_15m" | "15_30m" | "gt_30m" | null;
  visitor_type?: "general" | "with_invite" | "with_qr" | "other";
}

export interface FieldObservationReceipt {
  observation_id: string;
  deduplicated: boolean;
  status: ObservationStatus;
  expires_at: string;
  pulse: FieldPulseSummary;
}

export interface ShareCardCreateInput {
  decision_id?: string | null;
  question_type: "gate_access" | "shuttle_wait" | "queue" | "visitor_reg" | "canteen";
  venue_id?: string;
  spot_id?: string;
  time_window?: string;
  ttl_hours?: number;
}

export interface ShareCardPublicView {
  share_id: string;
  question_type: string;
  venue_id: string;
  spot_id: string;
  time_window: string;
  question_text: string;
  answer_options: { value: string; label: string }[];
  status: "open" | "closed" | "expired";
  expires_at: string;
  pulse: FieldPulseSummary;
}
