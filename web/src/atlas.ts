import type { Cluster, Phase, TeamFile } from "./types";

interface Silhouette {
  grid: number;
  cells: [number, number, number][];
}

export interface AtlasInput {
  team: TeamFile;
  clusters: Cluster[];
  phase: Phase;
  selectedId: string | null;
  silhouette: Silhouette | undefined;
  showSilhouette: boolean;
  showLabels: boolean;
}

export function drawAtlas(canvas: HTMLCanvasElement, input: AtlasInput): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const w = canvas.width;
  const h = canvas.height;
  const pad = 26;
  const size = Math.min(w, h) - pad * 2;

  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0f1319";
  ctx.fillRect(0, 0, w, h);

  // frame
  ctx.strokeStyle = "#2a323d";
  ctx.lineWidth = 1;
  ctx.strokeRect(pad, pad, size, size);

  const toX = (u: number) => pad + u * size;
  const toY = (v: number) => pad + (1 - v) * size;

  if (input.showSilhouette && input.silhouette) {
    const { grid, cells } = input.silhouette;
    const max = cells.reduce((m, c) => Math.max(m, c[2]), 1);
    const cell = size / grid;
    for (const [cx, cy, count] of cells) {
      const t = Math.log1p(count) / Math.log1p(max);
      ctx.fillStyle = `rgba(120, 150, 190, ${0.05 + 0.28 * t})`;
      ctx.fillRect(pad + cx * cell, pad + (grid - 1 - cy) * cell, cell + 0.5, cell + 0.5);
    }
  }

  // zones
  const sorted = [...input.clusters].sort((a, b) => a.rank - b.rank);
  for (const c of sorted) {
    const id = clusterKey(input.team, c);
    const selected = id === input.selectedId;
    const k = c.k[input.phase] ?? 0;
    const radius = 12 + Math.min(26, Math.sqrt(Math.max(k, 1)) * 6);
    const x = toX(c.u);
    const y = toY(c.v);
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = selected ? "rgba(31, 95, 191, 0.55)" : "rgba(31, 95, 191, 0.28)";
    ctx.fill();
    ctx.lineWidth = selected ? 2.5 : 1.5;
    ctx.strokeStyle = selected ? "#9dc1ff" : "#5f88c9";
    ctx.stroke();
    ctx.fillStyle = "#e8eefb";
    ctx.font = "600 12px Inter, system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(String(c.rank), x, y + 4);
    if (input.showLabels) {
      ctx.font = "500 11px Inter, system-ui, sans-serif";
      ctx.fillStyle = "#c8d3e3";
      ctx.textAlign = x > w - 140 ? "right" : "left";
      const dx = x > w - 140 ? -radius - 4 : radius + 4;
      ctx.fillText(`${c.agent} ${c.ability} ${k}/${c.gates.n}`, x + dx, y - 2);
    }
  }

  // orientation hint (data space, not game callouts)
  ctx.fillStyle = "#5c6a7d";
  ctx.font = "10px Inter, system-ui, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("data space · u →, v ↑ (from map bounds)", pad, h - 8);
}

function clusterKey(team: TeamFile, c: Cluster): string {
  return `${team.team.team_id}|${c.map}|${c.side}|${c.agent}|${c.ability}|${c.rank}`;
}

export function zoneDescription(c: Cluster): string {
  return `${c.agent} ${c.ability} zone ${c.rank}`;
}
