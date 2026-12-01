// Typed client for the VendorIQ API. The bearer token lives in sessionStorage so it is dropped when
// the tab closes.

const TOKEN_KEY = "viq.token";

export type Rating = "critical" | "high" | "medium" | "low";
export interface User { id: string; email: string; display_name: string; role: string }
export interface Me { user: User; tenant_name: string; is_sample: boolean; permissions: string[] }

export interface Factor { key: string; label: string; value: string; points: number; weight: number; contribution: number }
export interface RuleHit {
  rule_id: string; title: string; target: string; effect: "add" | "floor" | "cap" | "flag"; points: number;
  before: number; after: number; rationale: string; flag: string | null; escalate: boolean; references: string[];
}
export interface Component { key: string; label: string; base: number; score: number; factors: Factor[]; adjustments: RuleHit[] }
export interface Heat { likelihood: number; impact: number }
export interface ScoreResult {
  vendor_ref: string; vendor_name: string; ruleset_id: string; ruleset_version: string; as_of: string;
  components: Record<string, Component>; privacy_exposure: number; privacy_safeguard_gap: number; inherent: number;
  safeguard_gap: number; control_effectiveness: number; residual_base: number; residual: number; rating: Rating;
  tier: number; tier_label: string; residual_heat: Heat; inherent_heat: Heat; rules_fired: RuleHit[]; flags: string[];
  escalations: string[]; next_reassessment: string | null; summary: string; facts: Record<string, unknown>;
}
export interface Change {
  residual_before: number; residual_after: number; residual_delta: number; rating_before: Rating; rating_after: Rating;
  components: { key: string; label: string; before: number; after: number; delta: number }[];
  rules_added: string[]; rules_cleared: string[]; input_changes: { path: string; before: unknown; after: unknown }[];
  narrative: string;
}
export interface Profile {
  ref: string; name: string; service: string; category: string;
  criticality: { business_impact: number; data_classification: string; data_volume: string; integration: string; substitutability: string };
  locations: { hq: string; processing: string[]; subprocessors: string[] };
  privacy: { data_categories: string[]; has_dpa: boolean; transfer_mechanism: string; retention_defined: boolean;
    breach_notice_hours: number | null; subprocessors_disclosed: boolean; sells_or_shares: boolean };
  contract: { status: string; effective_date: string | null; renewal_date: string | null; review_status: string;
    last_reviewed: string | null; reviewer: string | null; clauses: string[]; notes: string | null };
  controls: Record<string, string>;
  assurance: { soc2_type2_date: string | null; iso27001_valid_until: string | null; pentest_date: string | null; questionnaire_completed: string | null };
  findings: { critical: number; high: number; medium: number; low: number };
}
export interface Assessment { id: string; assessed_on: string; ruleset_version: string; trigger: string; note: string | null; inherent: number; residual: number; rating: Rating; tier: number }
export interface VendorDetail {
  id: string; business_owner: string; status: string; profile: Profile; result: ScoreResult; change: Change | null;
  history: Assessment[]; contract_reviews: { id: string; review_status: string; reviewer: string | null; reviewed_on: string; notes: string | null }[];
  jurisdictions: Record<string, string>;
}
export interface RegisterRow {
  id: string; ref: string; name: string; service: string; category: string; business_owner: string; status: string;
  tier: number; tier_label: string; rating: Rating; inherent: number; residual: number; residual_change: number | null;
  components: Record<string, number>; hq: string; hq_name: string; contract_status: string; review_status: string;
  renewal_date: string | null; days_to_renewal: number | null; flags: number; escalations: number; assessed_on: string;
  next_reassessment: string | null; reassessment_overdue: boolean;
}
export interface Envelope<T> { tenant: string; is_sample: boolean; as_of: string; ruleset: string; notice: string; data: T }
export interface HeatVendor { id: string; ref: string; name: string; rating: Rating; score: number }
export interface HeatMapData { basis: string; cells: { likelihood: number; impact: number; count: number; vendors: HeatVendor[] }[]; axis: { likelihood: string[]; impact: string[] } }
export interface Summary {
  vendors: number; by_rating: Record<Rating, number>; by_tier: Record<string, number>; average_residual: number;
  average_inherent: number; tier_weighted_residual: number; escalations: { ref: string; name: string; issue: string; id: string }[];
  top: RegisterRow[]; movers: { id: string; ref: string; name: string; before: number; after: number; delta: number; narrative: string }[];
  renewing_90d: number; reassessments_overdue: number; top_rules: { rule_id: string; title: string; vendors: number }[];
}
export interface Jurisdiction {
  code: string; name: string; region: string; regime: string; restricted: boolean; score: number;
  dimensions: Record<string, number>; vendors: { ref: string; name: string; role: string }[]; sensitive_vendors: number; share_pct: number;
}
export interface CountryData {
  table: { id: string; version: string; notice: string; dimensions: Record<string, { weight: number; label: string }> };
  jurisdictions: Jurisdiction[]; vendors: { ref: string; name: string; country: number; footprint: string[]; rules: string[] }[];
}
export interface PrivacyRow {
  id: string; ref: string; name: string; categories: string[]; exposure: number; safeguard_gap: number; score: number;
  gaps: string[]; has_dpa: boolean; transfer_mechanism: string; transfer_gap: boolean; special: boolean; rules: string[];
}
export interface PrivacyData {
  vendors: PrivacyRow[]; categories: { key: string; label: string; vendors: number }[];
  safeguard_gaps: { key: string; label: string; vendors: number }[]; processing_personal_data: number; without_dpa: number;
}
export interface ContractRow {
  id: string; ref: string; name: string; tier: number; status: string; review_status: string; reviewer: string | null;
  last_reviewed: string | null; renewal_date: string | null; days_to_renewal: number | null; bucket: string; missing: string[];
  score: number; rules: string[];
}
export interface ContractData {
  contracts: ContractRow[]; review_status: Record<string, number>; renewing_90d: ContractRow[];
  clause_coverage: { clause: string; label: string; have: number; applicable: number; pct: number }[];
}
export interface ExecutiveReport {
  title: string; tenant: string; is_sample: boolean; as_of: string; ruleset: string; notice: string; headline: string;
  kpis: Record<string, number>; by_rating: Record<Rating, number>; by_tier: Record<string, number>; heatmap: HeatMapData;
  top_vendors: (RegisterRow & { summary: string; drivers: { label: string; score: number }[]; rules: string[] })[];
  escalations: Summary["escalations"]; actions: { ref: string; name: string; rule_id: string; action: string; priority: string; residual: number; owner: string }[];
  movers: Summary["movers"]; top_rules: Summary["top_rules"];
  jurisdictions: { code: string; name: string; score: number; restricted: boolean; regime: string; share_pct: number }[];
  privacy_hotspots: PrivacyRow[]; renewals: ContractRow[];
}
export interface Rule { id: string; title: string; target: string; when: unknown; effect: { type: string; points: number; flag: string | null; escalate: boolean }; rationale: string; references: string[] }
export interface Methodology {
  ruleset: { id: string; version: string; effective: string; description: string; model: Record<string, any>; rules: Rule[] };
  components: Record<string, string>; control_domains: Record<string, string>;
  country_table: { id: string; version: string; notice: string }; notice: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export const session = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = session.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  const res = await fetch(`/api/v1${path}`, { ...init, headers });
  if (res.status === 401 && token) { session.clear(); window.dispatchEvent(new Event("viq:signed-out")); }
  if (!res.ok) {
    let detail = res.statusText;
    try { const body = await res.json(); detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail); } catch { /* not JSON */ }
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(`/api/v1${path}`, { headers: { Authorization: `Bearer ${session.get() ?? ""}` } });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  login: (tenant: string, email: string, password: string) =>
    request<Me & { access_token: string }>("/auth/login", { method: "POST", body: JSON.stringify({ tenant, email, password }) }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<Me>("/auth/me"),
  vendors: () => request<RegisterRow[]>("/vendors"),
  vendor: (id: string) => request<VendorDetail>(`/vendors/${id}`),
  reviewContract: (id: string, body: { review_status: string; reviewer?: string; notes?: string }) =>
    request<VendorDetail>(`/vendors/${id}/contract-reviews`, { method: "POST", body: JSON.stringify(body) }),
  reassess: (id: string) => request<VendorDetail>(`/vendors/${id}/assess`, { method: "POST" }),
  summary: () => request<Envelope<Summary>>("/portfolio/summary"),
  heatmap: (basis: "residual" | "inherent") => request<Envelope<HeatMapData>>(`/portfolio/heatmap?basis=${basis}`),
  countries: () => request<Envelope<CountryData>>("/portfolio/countries"),
  privacy: () => request<Envelope<PrivacyData>>("/portfolio/privacy"),
  contracts: () => request<Envelope<ContractData>>("/portfolio/contracts"),
  methodology: () => request<Methodology>("/methodology"),
  report: () => request<ExecutiveReport>("/reports/executive"),
  downloadPdf: () => download("/reports/executive.pdf", "vendoriq-executive-report.pdf"),
  downloadXlsx: () => download("/reports/executive.xlsx", "vendoriq-executive-report.xlsx"),
  downloadGrc: () => download("/exports/grc", "vendoriq-grc-export.json"),
};
