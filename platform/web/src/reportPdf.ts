// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// PDF của báo cáo (ADR 0103): một hàm thuần dựng tài liệu pdfmake từ văn bản đã điền (report.ts), để kiểm thử không
// cần thư viện, và một hàm nạp pdfmake cùng phông khi người xuất bấm "Tải PDF". Khổ, lề, cỡ chữ theo thể thức văn bản
// hành chính ở mức gần đúng: A4 đứng, lề trên, dưới 20 mm, trái 30 mm, phải 15 mm, nội dung cỡ 14.

import type { FilledReport } from "./report";
import { BASE_FAMILY, fontRuns, loadFonts } from "./reportFont";

const MM = 72 / 25.4;
const mm = (value: number) => Math.round(value * MM * 100) / 100;

/** Lề theo thứ tự của pdfmake: trái, trên, phải, dưới. */
export const MARGINS: [number, number, number, number] = [mm(30), mm(20), mm(15), mm(20)];
const PAGE_WIDTH = mm(210);
const CONTENT_WIDTH = PAGE_WIDTH - MARGINS[0] - MARGINS[2];
// Phần đầu chia hai cột: tên đơn vị bên trái, quốc hiệu bên phải, rộng hơn vì dòng quốc hiệu dài.
const LEFT_WIDTH = CONTENT_WIDTH * 0.4;
const RIGHT_WIDTH = CONTENT_WIDTH - LEFT_WIDTH;

type Style = {
  bold?: boolean;
  italics?: boolean;
  fontSize?: number;
  alignment?: "left" | "center" | "right" | "justify";
  margin?: [number, number, number, number];
  leadingIndent?: number;
};

/** Một khối chữ đã chia theo họ phông (reportFont.ts); mọi chữ của tài liệu đi qua đây. */
const text = (value: string, style: Style = {}) => ({ text: fontRuns(value), ...style });

/** Đường kẻ ngắn ở giữa một cột, dưới tên đơn vị và dưới tiêu ngữ. */
const rule = (column: number, length: number) => ({
  canvas: [{ type: "line", x1: (column - length) / 2, y1: 0, x2: (column + length) / 2, y2: 0, lineWidth: 0.5 }],
  margin: [0, 2, 0, 6],
});

function header(report: FilledReport) {
  const left = [
    ...(report.issuerAbove ? [text(report.issuerAbove.toUpperCase(), { fontSize: 13, alignment: "center" })] : []),
    text(report.issuer.toUpperCase(), { fontSize: 13, bold: true, alignment: "center" }),
    rule(LEFT_WIDTH, 50),
    text(report.number, { fontSize: 13, alignment: "center" }),
  ];
  const right = [
    text("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", { fontSize: 12, bold: true, alignment: "center" }),
    text("Độc lập - Tự do - Hạnh phúc", { fontSize: 13, bold: true, alignment: "center" }),
    rule(RIGHT_WIDTH, 150),
    text(report.placeDate, { fontSize: 14, italics: true, alignment: "center" }),
  ];
  return {
    columns: [
      { width: LEFT_WIDTH, stack: left },
      { width: RIGHT_WIDTH, stack: right },
    ],
    columnGap: 0,
  };
}

function recipients(report: FilledReport) {
  if (report.recipients.length === 1) {
    return [text(`Kính gửi: ${report.recipients[0]}.`, { alignment: "center", margin: [0, 6, 0, 12] })];
  }
  return [
    text("Kính gửi:", { alignment: "center", margin: [0, 6, 0, 0] }),
    ...report.recipients.map((line, index) =>
      text(`- ${line}${index === report.recipients.length - 1 ? "." : ";"}`, {
        margin: [mm(40), 0, 0, index === report.recipients.length - 1 ? 12 : 0],
      }),
    ),
  ];
}

function body(report: FilledReport) {
  return report.body.flatMap((part) => {
    if (part.kind === "paragraph") {
      return [text(part.text, { alignment: "justify", leadingIndent: mm(10), margin: [0, 0, 0, 6] })];
    }
    const caption = part.caption ? [text(part.caption, { bold: true, margin: [0, 0, 0, 4] })] : [];
    if (part.empty) return [...caption, text(part.empty, { italics: true, margin: [0, 0, 0, 6] })];
    return [
      ...caption,
      {
        table: {
          headerRows: 1,
          widths: part.header.map((label) => (label === "STT" ? "auto" : "*")),
          body: [
            part.header.map((label) => text(label, { bold: true, alignment: "center" })),
            ...part.rows.map((row) => row.map((cell) => text(cell.text, cell.number ? { alignment: "right" } : {}))),
          ],
        },
        fontSize: 12,
        margin: [0, 0, 0, 8],
      },
    ];
  });
}

/** Nơi nhận bên trái, chỗ ký bên phải; chừa khoảng trống cho chữ ký và dấu. */
function closing(report: FilledReport) {
  const copies = [
    text("Nơi nhận:", { fontSize: 12, bold: true, italics: true }),
    ...report.copies.map((line, index) =>
      text(`- ${line}${index === report.copies.length - 1 ? "." : ";"}`, { fontSize: 11 }),
    ),
  ];
  const signature = report.signature.map((line) => text(line.toUpperCase(), { bold: true, alignment: "center" }));
  return {
    columns: [
      { width: LEFT_WIDTH, stack: copies },
      { width: RIGHT_WIDTH, stack: signature },
    ],
    columnGap: 0,
    margin: [0, 12, 0, 0],
    unbreakable: true,
  };
}

/** Tài liệu pdfmake của văn bản đã điền; không đọc mạng, không đọc ngày giờ. */
export function reportDocument(report: FilledReport) {
  return {
    pageSize: "A4" as const,
    pageOrientation: "portrait" as const,
    pageMargins: MARGINS,
    info: { title: `${report.kind} ${report.subject}` },
    defaultStyle: { font: BASE_FAMILY, fontSize: 14, lineHeight: 1.15 },
    content: [
      header(report),
      text(report.kind.toUpperCase(), { bold: true, alignment: "center", margin: [0, 18, 0, 0] }),
      text(report.subject, { bold: true, alignment: "center", margin: [0, 0, 0, 6] }),
      ...recipients(report),
      ...body(report),
      closing(report),
    ],
  };
}

export async function reportPdfBlob(report: FilledReport): Promise<Blob> {
  const [{ default: pdfMake }, { vfs, fonts }] = await Promise.all([import("pdfmake/build/pdfmake"), loadFonts()]);
  // addFonts gộp với phông đã có: danh mục xuất PDF bằng Roboto trên cùng một đối tượng pdfMake (catalogExportOffice.ts).
  pdfMake.addVirtualFileSystem(vfs);
  pdfMake.addFonts(fonts);
  return pdfMake.createPdf(reportDocument(report)).getBlob();
}
