export type User = {
  id: string; email: string; name: string; role: "user" | "analyst" | "org_admin" | "admin"; preferred_language: string; has_password?: boolean; created_at?: string;
  organization: { id: string; name: string; org_type: string; plan: string } | null;
};
export type Property = {
  id: string; ulpin?: string; state_code: string; state: string; district: string; taluk?: string; village: string; survey_no: string;
  khata_no?: string; address?: string; pincode?: string; land_use?: string; area_sqm?: number; current_owner?: string; data_source: string;
  is_mock: boolean; datasets_checked?: string[] | null; last_refreshed_at?: string; centroid?: [number, number]; geometry?: { type: "Polygon"; coordinates: number[][][] } | null;
  risk?: { score: number; grade: string; verdict?: string } | null;
};
export type LandRecord = {
  id: string; record_type: string; local_name: string; status: string; source: string; source_office?: string; source_reference?: string;
  period_from?: string; period_to?: string; data: Record<string, any>; is_mock: boolean; retrieved_at: string;
};
export type Factor = { code: string; title: string; severity: "low" | "medium" | "high" | "critical"; points: number; detail: string; params?: Record<string, any>; evidence: any[] };
export type Assessment = {
  id: string; property_id: string; score: number; grade: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"; verdict: string; confidence: number;
  factors: Factor[]; fraud_signals: { code: string; severity: string; detail: string; params?: Record<string, any> }[]; title_chain: TitleChain; summary: string; method: string;
  based_on_mock_data: boolean; created_at: string;
};
export type ChainLink = { seq: number; date: string; type: string; from: string; to: string; deed_no: string; office: string; consideration_inr?: number; guideline_value_inr?: number; mutated: boolean; continuous: boolean };
export type TitleChain = {
  years_requested: number; window_start: string; covered_from?: string; covers_window: boolean; total_transfers: number; links: ChainLink[];
  breaks: any[]; long_gaps: any[]; current_owner_per_chain?: string; current_owner_per_ror?: string; owner_consistent?: boolean | null;
  complete: boolean; completeness_score: number; is_mock?: boolean;
};
