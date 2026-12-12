import { jsPDF } from "jspdf";
import { PHASE_LABEL, type BriefItem, type Phase } from "./types";

export interface PdfContext {
  teamName: string;
  map: string;
  side: string;
  agent: string;
  ability: string;
  phase: Phase;
  items: BriefItem[];
  methodVersion: string;
  dataVersion: string;
  shareUrl: string;
  positionNote: string;
  overflow: boolean;
}

const MARGIN = 14;
const LINE = 5.2;

export function buildPdf(ctx: PdfContext): { doc: jsPDF; pages: number; overflow: boolean } {
  const doc = new jsPDF({ unit: "mm", format: "a4" });
  const width = doc.internal.pageSize.getWidth();
  const height = doc.internal.pageSize.getHeight();
  let y = MARGIN;

  doc.setFont("helvetica", "bold");
  doc.setFontSize(16);
  doc.text("Cold Read — pre-match brief", MARGIN, y);
  y += 7;

  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.setTextColor(90);
  const filterLine =
    `${ctx.teamName} · ${ctx.map} · ${sideWord(ctx.side)} · ${ctx.agent} ${ctx.ability} · ${PHASE_LABEL[ctx.phase]}`;
  doc.text(doc.splitTextToSize(filterLine, width - MARGIN * 2), MARGIN, y);
  y += 6;
  doc.text(`${ctx.methodVersion} · ${ctx.dataVersion} · generated ${new Date().toISOString().slice(0, 16)}Z`,
    MARGIN, y);
  y += 8;

  doc.setTextColor(20);
  let pages = 1;
  let overflow = false;

  for (const item of ctx.items) {
    const head = `${item.role} — ${item.agent} ${item.ability} zone (${item.map}, ${sideWord(item.side)})`;
    const counts = `${item.k}/${item.n} eligible rounds · ${item.series} series · ${PHASE_LABEL[item.phase]}`;
    const stability = item.stable
      ? `stable when any one series is removed (centre shift ${item.shift} cm)`
      : "stability not met — exploratory only";
    const body = item.text;

    const headLines = doc.splitTextToSize(head, width - MARGIN * 2);
    const bodyLines = doc.splitTextToSize(body, width - MARGIN * 2);
    const needed = headLines.length * LINE + LINE * 2 + bodyLines.length * LINE + 4;

    if (y + needed > height - MARGIN - 10) {
      doc.addPage();
      pages += 1;
      y = MARGIN;
      if (pages > 1) overflow = true;
    }

    doc.setFont("helvetica", "bold");
    doc.setFontSize(10.5);
    doc.text(headLines, MARGIN, y);
    y += headLines.length * LINE;

    doc.setFont("helvetica", "normal");
    doc.setFontSize(9);
    doc.text(counts, MARGIN, y);
    y += LINE;
    doc.text(stability, MARGIN, y);
    y += LINE;

    doc.setFontSize(10);
    doc.text(bodyLines, MARGIN, y);
    y += bodyLines.length * LINE + 4;

    doc.setDrawColor(210);
    doc.line(MARGIN, y - 2, width - MARGIN, y - 2);
    y += 2;
  }

  const footerY = height - 12;
  if (y > footerY - 6) {
    doc.addPage();
    pages += 1;
    overflow = true;
  }
  doc.setFontSize(8);
  doc.setTextColor(90);
  const note = doc.splitTextToSize(ctx.positionNote, width - MARGIN * 2);
  doc.text(note, MARGIN, footerY - note.length * 3.4);
  doc.text(doc.splitTextToSize(`Public aggregate: ${ctx.shareUrl}`, width - MARGIN * 2),
    MARGIN, footerY);

  return { doc, pages, overflow: overflow || ctx.overflow };
}

export function sideWord(side: string): string {
  if (side === "attacker") return "attack";
  if (side === "defender") return "defence";
  return side;
}

export function downloadPdf(ctx: PdfContext, filename: string): { pages: number; overflow: boolean } {
  const { doc, pages, overflow } = buildPdf(ctx);
  doc.save(filename);
  return { pages, overflow };
}
