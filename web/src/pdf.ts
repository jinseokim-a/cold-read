import { jsPDF } from "jspdf";

/**
 * One-page brief. The layout is measured in full before anything is drawn. If a statement does not
 * fit, nothing is exported and the caller is told which statement is the first that does not fit.
 * Font sizes are fixed: the brief never shrinks text and never truncates a statement.
 */

export interface PdfStatement {
  /** Full statement sentence, drawn in bold. */
  text: string;
  /** Counts line: k/n, share, series, phase, map/side. */
  facts: string;
  /** Stability line. */
  stability: string;
  /** Role the statement is addressed to. */
  role: string;
  /** Public aggregate link for the same team/map/side/agent/ability/phase/zone. */
  link: string;
  /** Optional PNG data URL of the zone card. Layout reserves the space either way. */
  thumb?: string | null;
}

export interface PdfContext {
  title: string;
  subtitle: string;
  statements: PdfStatement[];
  /** Footer notes (cast-position wording, observation limits, definitions). */
  notes: string[];
  versionLine: string;
}

export interface PdfFit {
  fits: boolean;
  /** Number of statements that fit on the page, in order. */
  fitCount: number;
  /** Index of the first statement that does not fit, or null. */
  overflowFrom: number | null;
}

const PAGE_W = 210;
const PAGE_H = 297;
const M = 15;
const CONTENT_W = PAGE_W - M * 2;
const THUMB = 28;
const GUTTER = 5;
const TEXT_X = M + THUMB + GUTTER;
const TEXT_W = CONTENT_W - THUMB - GUTTER;
const BLOCK_GAP = 5;

const PT = 0.3528; // mm per point

/** Line box in mm for a font size in pt. */
const lh = (size: number, factor = 1.3) => size * PT * factor;
/** Baseline offset from the top of a line box. */
const ascent = (size: number) => size * PT * 0.95;

type Style = { size: number; bold?: boolean; colour?: number };

const S = {
  kicker: { size: 7.5, bold: true, colour: 90 },
  title: { size: 17, bold: true, colour: 15 },
  subtitle: { size: 9, colour: 60 },
  statement: { size: 11.5, bold: true, colour: 15 },
  facts: { size: 9, colour: 35 },
  role: { size: 8, bold: true, colour: 35 },
  link: { size: 7.5, colour: 70 },
  note: { size: 7.5, colour: 70 },
} satisfies Record<string, Style>;

/** jsPDF's built-in Helvetica covers WinAnsi only; map the few characters we use outside it. */
export function pdfSafe(s: string): string {
  return s
    .replace(/[–—]/g, "-")
    .replace(/≥/g, ">=")
    .replace(/≤/g, "<=")
    .replace(/[‘’]/g, "'")
    .replace(/[“”]/g, '"')
    .replace(/→/g, "->")
    .replace(/[^\x20-\xff]/g, "?");
}

function setStyle(doc: jsPDF, st: Style): void {
  doc.setFont("helvetica", st.bold ? "bold" : "normal");
  doc.setFontSize(st.size);
  doc.setTextColor(st.colour ?? 20);
}

function wrap(doc: jsPDF, text: string, st: Style, width: number): string[] {
  setStyle(doc, st);
  return doc.splitTextToSize(pdfSafe(text), width) as string[];
}

/** Draw lines starting with the line box top at `top`; returns the new top. */
function lines(doc: jsPDF, ls: string[], st: Style, x: number, top: number, draw: boolean): number {
  const step = lh(st.size);
  if (draw) {
    setStyle(doc, st);
    ls.forEach((line, i) => doc.text(line, x, top + ascent(st.size) + i * step));
  }
  return top + ls.length * step;
}

interface Layout {
  bodyTop: number;
  bodyBottom: number;
  footerTop: number;
  heights: number[];
}

function measure(doc: jsPDF, ctx: PdfContext): Layout {
  // header
  let y = M;
  y += lh(S.kicker.size);
  y += wrap(doc, ctx.title, S.title, CONTENT_W).length * lh(S.title.size, 1.2);
  y += wrap(doc, ctx.subtitle, S.subtitle, CONTENT_W).length * lh(S.subtitle.size);
  y += 4; // rule + space
  const bodyTop = y;

  // footer, anchored to the bottom margin
  let footerH = 3; // rule + space
  for (const n of ctx.notes) footerH += wrap(doc, n, S.note, CONTENT_W).length * lh(S.note.size);
  footerH += lh(S.note.size); // version line
  const footerTop = PAGE_H - M - footerH;
  const bodyBottom = footerTop - 3;

  const heights = ctx.statements.map((s) => {
    let h = lh(S.role.size);
    h += wrap(doc, s.text, S.statement, TEXT_W).length * lh(S.statement.size, 1.25);
    h += 1;
    h += wrap(doc, s.facts, S.facts, TEXT_W).length * lh(S.facts.size);
    h += wrap(doc, s.stability, S.facts, TEXT_W).length * lh(S.facts.size);
    h += wrap(doc, s.link, S.link, TEXT_W).length * lh(S.link.size);
    return Math.max(THUMB, h);
  });
  return { bodyTop, bodyBottom, footerTop, heights };
}

function fitOf(layout: Layout): PdfFit {
  let y = layout.bodyTop;
  for (let i = 0; i < layout.heights.length; i++) {
    const end = y + layout.heights[i];
    if (end > layout.bodyBottom) return { fits: false, fitCount: i, overflowFrom: i };
    y = end + BLOCK_GAP;
  }
  return { fits: true, fitCount: layout.heights.length, overflowFrom: null };
}

/** Measure only. Cheap enough to run on every brief change for the on-screen preview. */
export function checkFit(ctx: PdfContext): PdfFit {
  const doc = new jsPDF({ unit: "mm", format: "a4" });
  return fitOf(measure(doc, ctx));
}

export function buildPdf(ctx: PdfContext): { doc: jsPDF | null; fit: PdfFit } {
  const doc = new jsPDF({ unit: "mm", format: "a4" });
  const layout = measure(doc, ctx);
  const fit = fitOf(layout);
  if (!fit.fits) return { doc: null, fit };

  doc.setProperties({ title: pdfSafe(ctx.title), subject: "Cold Read pre-match brief", creator: "Cold Read" });

  // header
  let y = M;
  y = lines(doc, ["COLD READ  -  PRE-MATCH BRIEF  -  CAST ZONES"], S.kicker, M, y, true);
  setStyle(doc, S.title);
  const titleLines = wrap(doc, ctx.title, S.title, CONTENT_W);
  titleLines.forEach((line, i) => doc.text(line, M, y + ascent(S.title.size) + i * lh(S.title.size, 1.2)));
  y += titleLines.length * lh(S.title.size, 1.2);
  y = lines(doc, wrap(doc, ctx.subtitle, S.subtitle, CONTENT_W), S.subtitle, M, y, true);
  y += 1.5;
  doc.setDrawColor(40);
  doc.setLineWidth(0.5);
  doc.line(M, y, PAGE_W - M, y);
  y = layout.bodyTop;

  // statements
  ctx.statements.forEach((s, i) => {
    const top = y;
    if (s.thumb) {
      doc.addImage(s.thumb, "PNG", M, top, THUMB, THUMB, undefined, "FAST");
    } else {
      doc.setDrawColor(170);
      doc.setLineWidth(0.2);
      doc.rect(M, top, THUMB, THUMB);
    }

    let ty = top;
    ty = lines(doc, wrap(doc, `${i + 1}.  For ${s.role}`.toUpperCase(), S.role, TEXT_W), S.role, TEXT_X, ty, true);
    setStyle(doc, S.statement);
    const st = wrap(doc, s.text, S.statement, TEXT_W);
    st.forEach((line, j) => doc.text(line, TEXT_X, ty + ascent(S.statement.size) + j * lh(S.statement.size, 1.25)));
    ty += st.length * lh(S.statement.size, 1.25) + 1;
    ty = lines(doc, wrap(doc, s.facts, S.facts, TEXT_W), S.facts, TEXT_X, ty, true);
    ty = lines(doc, wrap(doc, s.stability, S.facts, TEXT_W), S.facts, TEXT_X, ty, true);
    const linkLines = wrap(doc, s.link, S.link, TEXT_W);
    setStyle(doc, S.link);
    linkLines.forEach((line, j) => {
      const base = ty + ascent(S.link.size) + j * lh(S.link.size);
      doc.textWithLink(line, TEXT_X, base, { url: s.link });
    });

    y = top + layout.heights[i];
    if (i < ctx.statements.length - 1) {
      doc.setDrawColor(205);
      doc.setLineWidth(0.2);
      doc.line(M, y + BLOCK_GAP / 2, PAGE_W - M, y + BLOCK_GAP / 2);
    }
    y += BLOCK_GAP;
  });

  // footer
  let fy = layout.footerTop;
  doc.setDrawColor(40);
  doc.setLineWidth(0.3);
  doc.line(M, fy, PAGE_W - M, fy);
  fy += 3;
  for (const n of ctx.notes) fy = lines(doc, wrap(doc, n, S.note, CONTENT_W), S.note, M, fy, true);
  lines(doc, [pdfSafe(ctx.versionLine)], S.note, M, fy, true);

  return { doc, fit };
}

export function downloadPdf(ctx: PdfContext, filename: string): PdfFit {
  const { doc, fit } = buildPdf(ctx);
  if (doc) doc.save(filename);
  return fit;
}
