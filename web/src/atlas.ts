import { MIN_N, clusterId, type Cluster, type Phase } from "./types";

export interface Silhouette {
  grid: number;
  cells: [number, number, number][];
}

export interface AtlasInput {
  teamId: string;
  clusters: Cluster[];
  phase: Phase;
  /** Denominator for the current filter and phase. */
  n: number;
  selectedId: string | null;
  silhouette: Silhouette | undefined;
  showSilhouette: boolean;
  showLabels: boolean;
}

/** Drawing is done in a fixed logical square; the backing store is scaled for the device. */
export const LOGICAL = 720;
const PAD = 26;
const SIZE = LOGICAL - PAD * 2;

const toX = (u: number) => PAD + u * SIZE;
const toY = (v: number) => PAD + (1 - v) * SIZE;

function radiusFor(k: number): number {
  return 12 + Math.min(26, Math.sqrt(Math.max(k, 1)) * 6);
}

function prepareCanvas(canvas: HTMLCanvasElement): CanvasRenderingContext2D | null {
  const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
  const px = Math.round(LOGICAL * dpr);
  if (canvas.width !== px || canvas.height !== px) {
    canvas.width = px;
    canvas.height = px;
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return ctx;
}

function hatch(ctx: CanvasRenderingContext2D, colour: string): CanvasPattern | null {
  const tile = document.createElement("canvas");
  tile.width = 8;
  tile.height = 8;
  const t = tile.getContext("2d");
  if (!t) return null;
  t.strokeStyle = colour;
  t.lineWidth = 1.5;
  t.beginPath();
  t.moveTo(0, 8);
  t.lineTo(8, 0);
  t.moveTo(-2, 2);
  t.lineTo(2, -2);
  t.moveTo(6, 10);
  t.lineTo(10, 6);
  t.stroke();
  return ctx.createPattern(tile, "repeat");
}

function drawSilhouette(ctx: CanvasRenderingContext2D, s: Silhouette, x0: number, y0: number, size: number,
  colour: (t: number) => string): void {
  const max = s.cells.reduce((m, c) => Math.max(m, c[2]), 1);
  const cell = size / s.grid;
  for (const [cx, cy, count] of s.cells) {
    ctx.fillStyle = colour(Math.log1p(count) / Math.log1p(max));
    ctx.fillRect(x0 + cx * cell, y0 + (s.grid - 1 - cy) * cell, cell + 0.5, cell + 0.5);
  }
}

export function drawAtlas(canvas: HTMLCanvasElement, input: AtlasInput): void {
  const ctx = prepareCanvas(canvas);
  if (!ctx) return;

  ctx.fillStyle = "#0f1319";
  ctx.fillRect(0, 0, LOGICAL, LOGICAL);
  ctx.strokeStyle = "#2a323d";
  ctx.lineWidth = 1;
  ctx.strokeRect(PAD, PAD, SIZE, SIZE);

  if (input.showSilhouette && input.silhouette) {
    drawSilhouette(ctx, input.silhouette, PAD, PAD, SIZE, (t) => `rgba(120, 150, 190, ${0.05 + 0.28 * t})`);
  }

  const thin = input.n < MIN_N;
  const pattern = thin ? hatch(ctx, "rgba(240, 200, 120, 0.85)") : null;

  // Draw the selected zone last so it is never covered.
  const ordered = [...input.clusters].sort((a, b) => {
    const sa = clusterId(input.teamId, a) === input.selectedId ? 1 : 0;
    const sb = clusterId(input.teamId, b) === input.selectedId ? 1 : 0;
    return sa - sb || b.rank - a.rank;
  });

  for (const c of ordered) {
    const selected = clusterId(input.teamId, c) === input.selectedId;
    const k = c.k[input.phase] ?? 0;
    const r = radiusFor(k);
    const x = toX(c.u);
    const y = toY(c.v);

    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    if (k > 0) {
      ctx.fillStyle = selected ? "rgba(58, 130, 240, 0.6)" : "rgba(58, 130, 240, 0.28)";
      ctx.fill();
      if (pattern) {
        ctx.fillStyle = pattern;
        ctx.fill();
      }
    }
    ctx.setLineDash(k > 0 ? [] : [5, 4]);
    ctx.lineWidth = selected ? 3 : 1.5;
    ctx.strokeStyle = selected ? "#ffffff" : "#7fa6e0";
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = "#ffffff";
    ctx.font = "700 14px Inter, system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(c.rank), x, y);

    if (input.showLabels || selected) {
      const right = x > LOGICAL - 170;
      ctx.textAlign = right ? "right" : "left";
      ctx.font = `${selected ? 700 : 500} 13px Inter, system-ui, sans-serif`;
      ctx.fillStyle = selected ? "#ffffff" : "#c8d3e3";
      const label = k > 0 ? `${k}/${input.n}${thin ? " (n<20)" : ""}` : `0/${input.n} no cast`;
      ctx.fillText(label, x + (right ? -r - 6 : r + 6), y);
    }
  }

  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = "#9aa7b8";
  ctx.font = "12px Inter, system-ui, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("Data space from map bounds: u to the right, v up. Not game art.", PAD, LOGICAL - 8);
}

/** Zone under a pointer event, using the same geometry as drawAtlas. */
export function zoneAt(canvas: HTMLCanvasElement, clusters: Cluster[], phase: Phase,
  clientX: number, clientY: number): Cluster | null {
  const rect = canvas.getBoundingClientRect();
  if (rect.width === 0) return null;
  const x = ((clientX - rect.left) / rect.width) * LOGICAL;
  const y = ((clientY - rect.top) / rect.height) * LOGICAL;
  let best: { c: Cluster; d: number } | null = null;
  for (const c of clusters) {
    const d = Math.hypot(toX(c.u) - x, toY(c.v) - y);
    if (d <= Math.max(radiusFor(c.k[phase] ?? 0), 18) && (!best || d < best.d)) best = { c, d };
  }
  return best?.c ?? null;
}

/**
 * Small print-friendly map card for the PDF: light background, density silhouette, the zone ring
 * and its rank number. Returns a PNG data URL, or null if no 2D context is available.
 */
export function zoneThumbnail(silhouette: Silhouette | undefined, u: number, v: number, rank: number,
  px = 360): string | null {
  const canvas = document.createElement("canvas");
  canvas.width = px;
  canvas.height = px;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const pad = px * 0.04;
  const size = px - pad * 2;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, px, px);
  if (silhouette) {
    drawSilhouette(ctx, silhouette, pad, pad, size, (t) => `rgba(70, 80, 95, ${0.10 + 0.40 * t})`);
  }
  ctx.strokeStyle = "#9aa3ad";
  ctx.lineWidth = px / 180;
  ctx.strokeRect(pad, pad, size, size);

  const x = pad + u * size;
  const y = pad + (1 - v) * size;
  const r = px * 0.075;
  ctx.beginPath();
  ctx.arc(x, y, r * 1.9, 0, Math.PI * 2);
  ctx.strokeStyle = "#111111";
  ctx.lineWidth = px / 90;
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = "#111111";
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.font = `700 ${Math.round(r * 1.25)}px Helvetica, Arial, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(rank), x, y + r * 0.05);
  return canvas.toDataURL("image/png");
}
