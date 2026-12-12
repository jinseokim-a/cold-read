export type Phase = "action_all" | "0-20" | "20-40" | "40+" | "prep";

export const PHASES: Phase[] = ["action_all", "0-20", "20-40", "40+", "prep"];

export const PHASE_LABEL: Record<Phase, string> = {
  action_all: "action phase (all)",
  "0-20": "0–20 s",
  "20-40": "20–40 s",
  "40+": "40 s to round end",
  prep: "buy phase (prep)",
};

export interface TeamRef {
  slug: string;
  name: string;
  team_id: string;
  file?: string;
}

export interface Demo {
  team_ids?: string[];
  team_names?: string[];
  map?: string;
  side?: string;
  agent?: string;
  ability?: string;
  phase?: Phase;
  title?: string;
  data_note?: string;
}

export interface IndexFile {
  method_version: string;
  data_version: string;
  generated_at: string;
  teams: TeamRef[];
  maps: string[];
  abilities: string[];
  demo: Demo;
  notices: {
    position_rate?: { note?: string; games_by_patch?: Record<string, number> };
    phase_rule?: string;
    cast_only?: string;
    ingest?: Record<string, number>;
  };
  totals: { clusters: number; clusters_stable: number; rounds: number };
}

export interface Denominator {
  map: string;
  side: string;
  agent: string;
  n: Record<Phase, number>;
}

export interface Gates {
  n_ok: boolean;
  k_ok: boolean;
  series_ok: boolean;
  stable_ok: boolean;
  pinnable: boolean;
  n: number;
  k: number;
  series: number;
}

export interface Cluster {
  family?: "action" | "prep";
  map: string;
  side: string;
  agent: string;
  ability: string;
  rank: number;
  u: number;
  v: number;
  samples: number;
  k: Record<Phase, number>;
  series: number;
  stable: boolean;
  shift: number;
  gates: Gates;
}

export interface TeamFile {
  team: TeamRef;
  denominators: Denominator[];
  clusters: Cluster[];
  totals: { clusters: number; stable: number };
}

export interface BriefItem {
  id: string;
  role: string;
  order: number;
  addedAt: string;
  dataVersion: string;
  text: string;
  k: number;
  n: number;
  series: number;
  phase: Phase;
  map: string;
  side: string;
  agent: string;
  ability: string;
  stable: boolean;
  shift: number;
}

export interface StoredBrief {
  version: 1;
  teamSlug: string;
  filters: { map: string; side: string; agent: string; ability: string; phase: Phase };
  items: BriefItem[];
  dataVersion: string;
}

export const ROLES = ["IGL", "Duelist", "Initiator", "Controller", "Sentinel", "Coach"] as const;

/** Pin gates (n, k, series, stability) are computed by the pipeline for this phase only. */
export const GATE_PHASE: Phase = "action_all";

/** Thresholds from PRD 6.3; shown next to actual values, never relaxed in the UI. */
export const MIN_N = 20;
export const MIN_K = 5;
export const MIN_SERIES = 2;

export function clusterId(teamId: string, c: Cluster): string {
  return `${teamId}|${c.map}|${c.side}|${c.agent}|${c.ability}|${c.rank}`;
}

export function rankFromId(id: string): number {
  return Number(id.split("|").pop());
}

/** Display form of a data slug: "razorvine" -> "Razorvine", "high-tide" -> "High Tide". */
export function titleCase(slug: string): string {
  if (slug === "kay/o") return "KAY/O";
  return slug
    .split(/[-_ ]+/)
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w))
    .join(" ");
}

export function sideWord(side: string): string {
  if (side === "attacker") return "attack";
  if (side === "defender") return "defence";
  return side;
}

export function pct(k: number, n: number): string {
  return n > 0 ? `${Math.round((k / n) * 100)}%` : "";
}

/** "vyse" -> "Vyse", "razorvine" -> "Razorvine", "arc-rose" -> "Arc-Rose". */
export function displayName(value: string): string {
  return value
    .split("-")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join("-");
}
