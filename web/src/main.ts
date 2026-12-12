import { drawAtlas, zoneAt, zoneThumbnail } from "./atlas";
import { downloadPdf, type PdfContext } from "./pdf";
import { sideWord } from "./types";
import {
  PHASES, PHASE_LABEL, ROLES, clusterId, displayName,
  type BriefItem, type Cluster, type IndexFile, type Phase, type StoredBrief, type TeamFile,
} from "./types";

const DATA = "data";
const STORE_KEY = "coldread.brief.v1";

interface State {
  index: IndexFile;
  team: TeamFile;
  teams: Map<string, TeamFile>;
  silhouettes: Record<string, { grid: number; cells: [number, number, number][] }>;
  filters: { map: string; side: string; agent: string; ability: string; phase: Phase };
  selected: string | null;
  brief: BriefItem[];
  roleFilter: string;
}

const state = {} as State;

function $(id: string): HTMLElement {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing element #${id}`);
  return el;
}

function fmtPct(k: number, n: number): string {
  if (n <= 0) return "—";
  return `${((k / n) * 100).toFixed(0)}%`;
}

function ratio(k: number, n: number): string {
  return `${k}/${n}`;
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

/* ---------------------------------------------------------------- boot --- */

async function boot(): Promise<void> {
  const index = await getJson<IndexFile>(`${DATA}/index.json`);
  state.index = index;
  state.teams = new Map();
  state.silhouettes = await getJson(`${DATA}/silhouettes.json`);
  state.roleFilter = "all";
  state.brief = [];

  const params = new URLSearchParams(location.search);
  const demo = index.demo ?? {};
  const teamSlug = params.get("team") ?? index.teams[0]?.slug ?? "";
  const team = await loadTeam(teamSlug);
  state.team = team;

  state.filters = {
    map: params.get("map") ?? demo.map ?? team.clusters[0]?.map ?? team.denominators[0]?.map ?? "",
    side: params.get("side") ?? demo.side ?? team.denominators[0]?.side ?? "defender",
    agent: params.get("agent") ?? demo.agent ?? team.denominators[0]?.agent ?? "",
    ability: params.get("ability") ?? demo.ability ?? team.clusters[0]?.ability ?? "",
    phase: (params.get("phase") as Phase) ?? demo.phase ?? "action_all",
  };
  if (!PHASES.includes(state.filters.phase)) state.filters.phase = "action_all";

  renderMeta();
  buildFilterControls();
  restoreBrief();
  selectFilters({ notify: false });
  renderAll();
}

async function loadTeam(slug: string): Promise<TeamFile> {
  const cached = state.teams?.get(slug);
  if (cached) return cached;
  const ref = state.index.teams.find((t) => t.slug === slug) ?? state.index.teams[0];
  if (!ref) throw new Error("no teams in data/index.json");
  const team = await getJson<TeamFile>(`${DATA}/${ref.file ?? `team-${ref.slug}.json`}`);
  state.teams?.set(ref.slug, team);
  return team;
}

/* --------------------------------------------------------------- meta ---- */

function renderMeta(): void {
  const { index } = state;
  if (!index) return;
  $("meta").innerHTML = `
    <div>${index.teams.length} team · ${index.totals.clusters} zones · ${index.totals.rounds} rounds</div>
    <div>${index.method_version} · ${index.data_version}</div>`;
  $("foot-meta").textContent =
    `Data: GRID series feeds via the Cloud9 hackathon starter (not redistributed). ` +
    `Method ${index.method_version}. Built ${index.generated_at}.`;
}

/* ------------------------------------------------------------ filters ---- */

function buildFilterControls(): void {
  const el = $("filters");
  el.innerHTML = "";
  const { index, team } = state as State;

  el.appendChild(select("Team", index.teams.map((t) => [t.slug, t.name]), currentTeamSlug(), (v) => {
    void switchTeam(v);
  }));
  el.appendChild(select("Map", mapsFor(team).map((m) => [m, m]), state.filters!.map, (v) => {
    state.filters!.map = v;
    state.filters!.ability = firstAbility() ?? state.filters!.ability;
    selectFilters();
  }));
  el.appendChild(select("Side", [["defender", "defence"], ["attacker", "attack"]], state.filters!.side, (v) => {
    state.filters!.side = v;
    selectFilters();
  }));
  el.appendChild(select("Agent", agentsFor(team).map((a) => [a, a]), state.filters!.agent, (v) => {
    state.filters!.agent = v;
    state.filters!.ability = firstAbility() ?? state.filters!.ability;
    selectFilters();
  }));
  el.appendChild(select("Ability", abilitiesFor().map((a) => [a, a]), state.filters!.ability, (v) => {
    state.filters!.ability = v;
    selectFilters();
  }));
  el.appendChild(select("Phase", PHASES.map((p) => [p, PHASE_LABEL[p]]), state.filters!.phase, (v) => {
    state.filters!.phase = v as Phase;
    selectFilters();
  }));
}

function currentTeamSlug(): string {
  return state.team?.team.slug ?? "";
}

function mapsFor(team: TeamFile): string[] {
  return [...new Set(team.denominators.map((d) => d.map))].sort();
}

function agentsFor(team: TeamFile): string[] {
  const { map, side } = state.filters!;
  const set = new Set(team.denominators.filter((d) => d.map === map && d.side === side).map((d) => d.agent));
  return [...set].sort();
}

function abilitiesFor(): string[] {
  const rows = visibleClustersAll();
  const set = new Set(rows.map((c) => c.ability));
  if (set.size === 0 && state.filters!.ability) set.add(state.filters!.ability);
  return [...set].sort();
}

function firstAbility(): string | null {
  const rows = filteredClusters().sort((a, b) => b.gates.k - a.gates.k);
  return rows[0]?.ability ?? null;
}

function select(label: string, options: [string, string][], value: string, onChange: (v: string) => void): HTMLElement {
  const wrap = document.createElement("label");
  wrap.textContent = label;
  const sel = document.createElement("select");
  for (const [v, text] of options) {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = text;
    if (v === value) opt.selected = true;
    sel.appendChild(opt);
  }
  sel.addEventListener("change", () => onChange(sel.value));
  wrap.appendChild(sel);
  return wrap;
}

async function switchTeam(slug: string): Promise<void> {
  state.team = await loadTeam(slug);
  const team = state.team;
  state.filters = {
    map: mapsFor(team)[0] ?? "",
    side: "defender",
    agent: agentsFor(team)[0] ?? "",
    ability: "",
    phase: state.filters?.phase ?? "action_all",
  };
  state.filters.ability = firstAbility() ?? "";
  clearBrief(false);
  buildFilterControls();
  selectFilters();
}

function selectFilters(opts: { notify?: boolean } = {}): void {
  const f = state.filters!;
  const team = state.team!;
  const agents = agentsFor(team);
  if (!agents.includes(f.agent)) f.agent = agents[0] ?? "";
  const abilities = abilitiesFor();
  if (abilities.length && !abilities.includes(f.ability)) f.ability = abilities[0];
  const params = new URLSearchParams({ team: team.team.slug, map: f.map, side: f.side, agent: f.agent, ability: f.ability, phase: f.phase });
  history.replaceState(null, "", `?${params.toString()}`);
  buildFilterControls();
  renderAll();
  if (opts.notify !== false) announce("Filters updated.");
}

/* ------------------------------------------------------------ clusters -- */

function visibleClustersAll(): Cluster[] {
  const team = state.team;
  if (!team) return [];
  const { map, side, agent } = state.filters!;
  return team.clusters.filter((c) => c.map === map && c.side === side && c.agent === agent);
}

function familyForPhase(phase: Phase): "action" | "prep" {
  return phase === "prep" ? "prep" : "action";
}

function filteredClusters(): Cluster[] {
  const { ability, phase } = state.filters!;
  const family = familyForPhase(phase);
  const rows = visibleClustersAll().filter((c) => (c.family ?? "action") === family);
  const subset = ability ? rows.filter((c) => c.ability === ability) : rows;
  return subset.sort((a, b) => (b.k[phase] ?? 0) - (a.k[phase] ?? 0) || a.rank - b.rank);
}

function denominatorFor(): number {
  const { map, side, agent, phase } = state.filters!;
  const row = state.team?.denominators.find((d) => d.map === map && d.side === side && d.agent === agent);
  return row?.n[phase] ?? 0;
}

/* -------------------------------------------------------------- render -- */

function renderAll(): void {
  renderDenominator();
  renderLead();
  renderAtlas();
  renderZones();
  renderEvidence();
  renderBrief();
}

function renderDenominator(): void {
  const f = state.filters!;
  const n = denominatorFor();
  const team = state.team!.team.name;
  const el = $("denominator");
  el.innerHTML = `
    <div><strong>n = ${n}</strong> eligible ${team} rounds</div>
    <div class="hint">${f.map} · ${sideWord(f.side)} · ${displayName(f.agent)} · ${PHASE_LABEL[f.phase]}</div>`;
  $("phase-hint").textContent = phaseHint(f.phase);
  const obs = $("obs-note");
  if (obs) {
    const note = state.index!.notices.position_rate?.note ?? "";
    obs.textContent = `${note} Cast positions are where the player stood, not where the utility landed.`;
  }
  const cap = $("summary-caption");
  if (cap) cap.textContent = `Zones for ${f.map} · ${sideWord(f.side)} · ${displayName(f.agent)} · ${PHASE_LABEL[f.phase]}; n = ${n} eligible rounds`;
}

function phaseHint(phase: Phase): string {
  const index = state.index!;
  if (phase === "prep") {
    return "Buy phase runs from freeze time to the barrier drop. Casts placed here belong to the round that is about to start, and they are clustered separately from action-phase casts.";
  }
  if (phase === "action_all") {
    return "Action phase only; buy-phase casts are never added to this denominator. " + (index.notices.phase_rule ?? "");
  }
  return "Round clock starts at the action-phase start (the end of freeze time).";
}

function renderAtlas(): void {
  const canvas = $("atlas-canvas") as HTMLCanvasElement;
  const f = state.filters!;
  const rows = filteredClusters();
  const silhouette = state.silhouettes[f.map];
  drawAtlas(canvas, {
    teamId: state.team!.team.team_id,
    clusters: rows,
    phase: f.phase,
    n: denominatorFor(),
    selectedId: state.selected,
    silhouette,
    showSilhouette: ($("show-silhouette") as HTMLInputElement).checked,
    showLabels: ($("show-labels") as HTMLInputElement).checked,
  });
  $("atlas-caption").textContent =
    `${f.map} · ${sideWord(f.side)} · ${displayName(f.agent)} · ${rows.length} zone${rows.length === 1 ? "" : "s"} for ${PHASE_LABEL[f.phase]}. ` +
    `Circle size is k. Background is a density silhouette from positional samples, not game art.`;

  canvas.onclick = (ev) => {
    const hit = zoneAt(canvas, rows, f.phase, ev.clientX, ev.clientY);
    if (hit) selectZone(hit);
  };
  canvas.onkeydown = (ev) => {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    const current = rows.findIndex((r) => clusterId(state.team!.team.team_id, r) === state.selected);
    if (current < 0 && rows.length > 0) {
      ev.preventDefault();
      selectZone(rows[0]);
    }
  };
}

function selectZone(c: Cluster): void {
  state.selected = clusterId(state.team!.team.team_id, c);
  renderAtlas();
  renderZones();
  renderEvidence();
  renderLead();
}

function renderLead(): void {
  const body = $("lead-body");
  const rows = filteredClusters();
  const c = rows.find((r) => clusterId(state.team!.team.team_id, r) === state.selected) ?? rows[0];
  if (!c) {
    body.innerHTML = `<p class="hint">No zone for this filter yet. Widen the phase or pick another agent.</p>`;
    return;
  }
  const f = state.filters!;
  const n = denominatorFor();
  const k = c.k[f.phase] ?? 0;
  const share = n >= 20 ? ` (${((k / n) * 100).toFixed(0)}%)` : "";
  const gates = [
    gateChip(c.gates.n_ok, `n ${c.gates.n}`),
    gateChip(c.gates.k_ok, `k ${c.gates.k}`),
    gateChip(c.gates.series_ok, `${c.gates.series} series`),
    gateChip(c.stable, c.stable ? `stable, shift ${c.shift} cm` : "unstable"),
  ].join(" ");
  body.innerHTML = `
    <p class="lead-line"><b>${state.team!.team.name}</b> cast <b>${displayName(c.agent)} ${displayName(c.ability)}</b> from this zone in
      <b>${k} of ${n}</b> eligible rounds${share}, confirmed in <b>${c.series} series</b>
      (${PHASE_LABEL[f.phase]}, ${f.map} ${sideWord(f.side)}).</p>
    <div class="lead-gates">${gates}</div>
    <div class="lead-actions">
      <button type="button" id="lead-pin" ${c.gates.pinnable ? "" : "disabled"}>${c.gates.pinnable ? "Pin to brief" : "Not pinnable"}</button>
      <span class="hint">${c.gates.pinnable ? "Passes every gate." : "A gate is below its threshold; see the zone list."}</span>
    </div>`;
  const pin = document.getElementById("lead-pin") as HTMLButtonElement | null;
  pin?.addEventListener("click", () => pinStatement(c));
}

function gateChip(ok: boolean, label: string): string {
  return `<span class="chip ${ok ? "ok" : "warn"}">${ok ? "pass" : "fail"} · ${label}</span>`;
}

function renderZones(): void {
  const list = $("zone-list");
  const f = state.filters!;
  const n = denominatorFor();
  const rows = filteredClusters();
  list.innerHTML = "";
  $("zones-empty").hidden = rows.length > 0;

  if (rows.length === 0) {
    $("zones-empty").textContent = n === 0
      ? "No eligible observed rounds for this filter, so there is nothing to describe. Try another map, side or phase."
      : "No zone passes the 5-round cluster floor for this filter. Narrow the phase or pick another agent.";
    renderSummaryTable(rows, n);
    return;
  }

  for (const c of rows) {
    const id = clusterId(state.team!.team.team_id, c);
    const k = c.k[f.phase] ?? 0;
    const li = document.createElement("li");
    li.className = "zone";
    li.tabIndex = 0;
    li.setAttribute("aria-current", state.selected === id ? "true" : "false");
    li.innerHTML = `
      <div>
        <h3>Zone ${c.rank} — ${displayName(c.agent)} ${displayName(c.ability)}</h3>
        <div class="nums">${ratio(k, n)} rounds${n >= 20 ? ` · ${fmtPct(k, n)} of eligible rounds` : " · sample below 20, counts only"}</div>
      </div>
      <button type="button" class="pin" ${c.gates.pinnable ? "" : "disabled"}>${c.gates.pinnable ? "Pin" : "Not pinnable"}</button>
      <div class="chips">
        <span class="chip ${c.gates.n_ok ? "ok" : "warn"}">n ${c.gates.n_ok ? "≥20" : "<20"} (${c.gates.n})</span>
        <span class="chip ${c.gates.k_ok ? "ok" : "warn"}">k ${c.gates.k_ok ? "≥5" : "<5"} (${c.gates.k})</span>
        <span class="chip ${c.gates.series_ok ? "ok" : "warn"}">series ${c.gates.series}</span>
        <span class="chip ${c.stable ? "ok" : "bad"}">${c.stable ? `stable (shift ${c.shift} cm)` : "unstable"}</span>
        <span class="chip">${c.samples} casts</span>
      </div>`;

    const pin = li.querySelector("button.pin") as HTMLButtonElement;
    pin?.addEventListener("click", (ev) => {
      ev.stopPropagation();
      pinStatement(c);
    });
    li.addEventListener("click", () => {
      state.selected = id;
      renderAtlas();
      renderZones();
      renderEvidence();
    });
    li.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        state.selected = id;
        renderAtlas();
        renderZones();
        renderEvidence();
      }
    });
    list.appendChild(li);
  }
  renderSummaryTable(rows, n);
}

function renderSummaryTable(rows: Cluster[], n: number): void {
  const tbody = document.querySelector("#summary-table tbody");
  if (!tbody) return;
  tbody.innerHTML = "";
  for (const c of rows) {
    const k = c.k[state.filters!.phase] ?? 0;
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${c.rank} (${c.u.toFixed(2)}, ${c.v.toFixed(2)})</td>
      <td>${displayName(c.agent)} ${displayName(c.ability)}</td>
      <td>${ratio(k, n)}</td>
      <td>${c.series}</td>
      <td>${c.stable ? "stable" : "unstable"}</td>
      <td>${c.gates.pinnable ? "yes" : "no"}</td>`;
    tbody.appendChild(tr);
  }
}

function renderEvidence(): void {
  const body = $("evidence-body");
  const rows = filteredClusters();
  const c = rows.find((r) => clusterId(state.team!.team.team_id, r) === state.selected) ?? rows[0];
  if (!c) {
    body.innerHTML = `<p class="hint">Select a zone to see its gates, denominators and exclusions.</p>`;
    return;
  }
  state.selected = clusterId(state.team!.team.team_id, c);
  const f = state.filters!;
  const n = denominatorFor();
  const k = c.k[f.phase] ?? 0;
  const ingest = state.index!.notices.ingest ?? {};
  const gate = (ok: boolean, label: string, value: string) =>
    `<li><span class="chip ${ok ? "ok" : "warn"}">${ok ? "pass" : "fail"}</span> ${label} — ${value}</li>`;

  body.innerHTML = `
    <div class="evidence-grid">
      <div class="evidence-card">
        <h3>Statement</h3>
        <p><b>${state.team!.team.name}</b> · ${f.map} · ${sideWord(f.side)} · ${displayName(c.agent)} ${displayName(c.ability)}</p>
        <p><b>${ratio(k, n)}</b> eligible rounds ${n >= 20 ? `(${fmtPct(k, n)})` : "(sample below 20: counts only)"} · ${c.series} series</p>
      </div>
      <div class="evidence-card">
        <h3>Definition</h3>
        <p>k = distinct rounds with a cast inside this zone in ${PHASE_LABEL[f.phase]}.</p>
        <p>n = eligible rounds where the agent was in the composition and the phase was observable${f.phase === "prep" ? " (buy phase with a unique following round)" : ""}.</p>
      </div>
      <div class="evidence-card">
        <h3>Zone</h3>
        <p>centre u=${c.u.toFixed(3)}, v=${c.v.toFixed(3)} · ${c.samples} cast samples</p>
        <p>${c.stable ? `leave-one-series-out stable (max centre shift ${c.shift} cm)` : "not stable when a series is removed"}</p>
      </div>
      <div class="evidence-card">
        <h3>Exclusions in this build</h3>
        <p>unlinked casts: ${ingest.unlinked ?? "n/a"} · rounds: ${ingest.rounds ?? "n/a"} · series: ${ingest.series ?? "n/a"}</p>
        <p class="hint">Detailed round identifiers are kept local; this build publishes aggregates only.</p>
      </div>
    </div>
    <ul class="gate-list">
      ${gate(c.gates.n_ok, "sample", `n=${c.gates.n} (min 20)`)}
      ${gate(c.gates.k_ok, "rounds in zone", `k=${c.gates.k} (min 5)`)}
      ${gate(c.gates.series_ok, "series support", `${c.gates.series} (min 2)`)}
      ${gate(c.gates.stable_ok, "stability", c.stable ? "pass" : "fail")}
    </ul>
    <p class="warn-banner">Zones describe where a player <b>cast</b> an ability. The data does not record where the device landed,
      and no win-rate or purchase claim is made from it.</p>`;
}

/* --------------------------------------------------------------- brief -- */

function pinStatement(c: Cluster): void {
  if (!c.gates.pinnable) {
    announce("This zone does not pass every gate, so it cannot be pinned.");
    return;
  }
  const f = state.filters!;
  const n = denominatorFor();
  const k = c.k[f.phase] ?? 0;
  const id = clusterId(state.team!.team.team_id, c);
  if (state.brief.some((b) => b.id === id && b.phase === f.phase)) {
    announce("Already pinned for this phase.");
    return;
  }
  const item: BriefItem = {
    id,
    role: "Coach",
    order: state.brief.length,
    addedAt: new Date().toISOString(),
    dataVersion: state.index!.data_version,
    text: statementText(c, k, n),
    k, n, series: c.series, phase: f.phase,
    map: f.map, side: f.side, agent: c.agent, ability: c.ability,
    stable: c.stable, shift: c.shift,
  };
  state.brief.push(item);
  persist();
  renderBrief();
  announce("Pinned.");
}

function statementText(c: Cluster, k: number, n: number): string {
  const share = n >= 20 ? ` (${fmtPct(k, n)})` : "";
  return `${state.team!.team.name} cast ${displayName(c.agent)} ${displayName(c.ability)} from this zone in ${k} of ${n} eligible rounds${share}, ` +
    `confirmed in ${c.series} series, ${PHASE_LABEL[state.filters!.phase]}.`;
}

function renderBrief(): void {
  const list = $("brief-list");
  const empty = $("brief-empty");
  list.innerHTML = "";
  const items = state.brief
    .filter((b) => state.roleFilter === "all" || b.role === state.roleFilter)
    .sort((a, b) => a.order - b.order);
  empty.hidden = state.brief.length > 0;

  for (const b of items) {
    const li = document.createElement("li");
    li.className = "statement";
    li.innerHTML = `
      <div class="line">${escapeHtml(b.text)}</div>
      <div class="line hint">${b.k}/${b.n} · ${b.series} series · ${PHASE_LABEL[b.phase]} · ${b.stable ? "stable" : "exploratory"} · ${b.dataVersion}</div>
      <div class="controls">
        <label class="sr-only" for="role-${b.order}">Role for this statement</label>
        <select id="role-${b.order}" data-id="${b.id}" data-phase="${b.phase}" class="role"></select>
        <button type="button" class="ghost up">Up</button>
        <button type="button" class="ghost down">Down</button>
        <button type="button" class="ghost remove">Remove</button>
      </div>`;
    const sel = li.querySelector("select.role") as HTMLSelectElement;
    for (const role of ROLES) {
      const opt = document.createElement("option");
      opt.value = role;
      opt.textContent = role;
      if (role === b.role) opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => {
      b.role = sel.value;
      persist();
      renderBrief();
    });
    (li.querySelector("button.up") as HTMLButtonElement).addEventListener("click", () => move(b, -1));
    (li.querySelector("button.down") as HTMLButtonElement).addEventListener("click", () => move(b, 1));
    (li.querySelector("button.remove") as HTMLButtonElement).addEventListener("click", () => {
      state.brief = state.brief.filter((x) => x !== b);
      renumber();
      persist();
      renderBrief();
    });
    list.appendChild(li);
  }
  $("status").textContent = `${state.brief.length} statement${state.brief.length === 1 ? "" : "s"} in the brief.`;
}

function move(item: BriefItem, delta: number): void {
  const ordered = [...state.brief].sort((a, b) => a.order - b.order);
  const idx = ordered.indexOf(item);
  const next = idx + delta;
  if (next < 0 || next >= ordered.length) return;
  const tmp = ordered[next];
  ordered[next] = ordered[idx];
  ordered[next] = tmp;
  ordered[idx] = tmp;
  ordered.forEach((b, i) => (b.order = i));
  persist();
  renderBrief();
}

function renumber(): void {
  [...state.brief].sort((a, b) => a.order - b.order).forEach((b, i) => (b.order = i));
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch] ?? ch));
}

function announce(msg: string): void {
  const el = $("status");
  el.textContent = msg;
}

/* ---------------------------------------------------------- persistence -- */

function persist(): void {
  const f = state.filters!;
  const payload: StoredBrief = {
    version: 1,
    teamSlug: state.team!.team.slug,
    filters: { ...f },
    items: state.brief,
    dataVersion: state.index!.data_version,
  };
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(payload));
  } catch {
    announce("Could not save the brief in this browser (storage disabled).");
  }
}

function restoreBrief(): void {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(STORE_KEY);
  } catch {
    return;
  }
  if (!raw) return;
  try {
    const stored = JSON.parse(raw) as StoredBrief;
    if (stored.version !== 1) return;
    if (stored.dataVersion !== state.index!.data_version) {
      state.brief = [];
      announce("A newer data build is loaded. Pinned statements were not restored; please re-review and pin again.");
      return;
    }
    state.brief = stored.items ?? [];
  } catch {
    state.brief = [];
  }
}

function clearBrief(announceIt = true): void {
  state.brief = [];
  try {
    localStorage.removeItem(STORE_KEY);
  } catch {
    /* ignore */
  }
  if (announceIt) {
    renderBrief();
    announce("Brief cleared.");
  }
}

/* --------------------------------------------------------------- export -- */

function shareUrl(): string {
  const f = state.filters!;
  const params = new URLSearchParams({ team: state.team!.team.slug, map: f.map, side: f.side, agent: f.agent, ability: f.ability, phase: f.phase });
  return `${location.origin}${location.pathname}?${params.toString()}`;
}

function thumbFor(b: BriefItem): string | null {
  const uv = zoneUv(b);
  return zoneThumbnail(state.silhouettes[b.map], uv.u, uv.v, rankOf(b));
}

function rankOf(b: BriefItem): number {
  const parts = b.id.split("|");
  return Number(parts[parts.length - 1]) || 1;
}

function zoneUv(b: BriefItem): { u: number; v: number } {
  const team = state.team!;
  const c = team.clusters.find((row) => clusterId(team.team.team_id, row) === b.id);
  return { u: c?.u ?? 0.5, v: c?.v ?? 0.5 };
}

function exportPdf(): void {
  if (state.brief.length === 0) {
    announce("Pin at least one statement before exporting.");
    return;
  }
  const f = state.filters!;
  const items = [...state.brief].sort((a, b) => a.order - b.order);
  const link = shareUrl();
  const ctx: PdfContext = {
    title: "Cold Read — pre-match brief",
    subtitle:
      `${state.team!.team.name} · ${f.map} · ${sideWord(f.side)} · ${displayName(f.agent)} ${displayName(f.ability)} · ${PHASE_LABEL[f.phase]}`,
    statements: items.map((b) => ({
      text: b.text,
      facts: `${b.k}/${b.n} eligible rounds · ${b.series} series · ${PHASE_LABEL[b.phase]} · ${b.map}, ${sideWord(b.side)}`,
      stability: b.stable
        ? `stable when any one series is removed (centre shift ${b.shift} cm)`
        : "stability not met — exploratory only",
      role: b.role,
      link,
      thumb: thumbFor(b),
    })),
    notes: [
      "Zones are cast positions. The data does not record where a device or projectile lands, so no statement here says where utility was placed.",
      "k counts distinct eligible rounds in the zone; n counts eligible rounds for this composition and phase, including rounds with no cast. A round can sit in more than one zone, so zone counts are not additive.",
      "An Operator or buy-rate claim is not part of this release.",
      state.index!.notices.position_rate?.note ?? "",
    ].filter(Boolean),
    versionLine: `${state.index!.method_version} · ${state.index!.data_version}`,
  };
  const fit = downloadPdf(ctx, `coldread-brief-${state.team!.team.slug}-${f.map}.pdf`);
  if (!fit.fits) {
    announce(
      `Only ${fit.fitCount} of ${items.length} statements fit on one page, so nothing was exported. ` +
      `Remove or split the brief, then export again.`,
    );
    return;
  }
  announce("Exported a one-page PDF.");
}

/* ------------------------------------------------------------- wiring --- */

function wire(): void {
  $("export-pdf").addEventListener("click", exportPdf);
  $("copy-link").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(shareUrl());
      announce("Link copied.");
    } catch {
      announce(shareUrl());
    }
  });
  $("clear-brief").addEventListener("click", () => clearBrief());
  $("role-filter").addEventListener("change", (ev) => {
    state.roleFilter = (ev.target as HTMLSelectElement).value;
    renderBrief();
  });
  $("show-silhouette").addEventListener("change", renderAtlas);
  $("show-labels").addEventListener("change", renderAtlas);
  const roleFilter = $("role-filter") as HTMLSelectElement;
  for (const role of ["all", ...ROLES]) {
    const opt = document.createElement("option");
    opt.value = role;
    opt.textContent = role;
    roleFilter.appendChild(opt);
  }
}

wire();
void boot().catch((err: unknown) => {
  const message = err instanceof Error ? err.message : String(err);
  document.body.insertAdjacentHTML("afterbegin",
    `<div class="warn-banner" role="alert">Could not load the scouting data: ${escapeHtml(message)}</div>`);
});
