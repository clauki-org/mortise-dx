// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử PDF của báo cáo (ADR 0103) không cần pdfmake: khổ, lề, cỡ chữ của tài liệu, mọi chữ tiếng Việt có trong
// một tập phông đóng gói, và số trên tài liệu đúng bằng số của văn bản đã điền (cũng là số của bản xem trước).

import { describe, expect, it } from "vitest";
import type { FilledReport } from "./report";
import { BASE_FAMILY, familyOf, fontRuns } from "./reportFont";
import { MARGINS, reportDocument } from "./reportPdf";

const REPORT: FilledReport = {
  title: "Báo cáo rà soát",
  issuerAbove: "Ủy ban nhân dân",
  issuer: "Xã Thanh Đông (Tỉnh Thanh Lam)",
  number: "Số: 12/BC-UBND",
  placeDate: "Thanh Đông, ngày 02 tháng 12 năm 2026",
  kind: "Báo cáo",
  subject: "Kết quả rà soát diện tích nhà làm việc",
  recipients: ["Ủy ban nhân dân tỉnh"],
  body: [
    { kind: "paragraph", text: "Tổng diện tích đang sử dụng là 1.000 m², vượt định mức 420 m²." },
    {
      kind: "table",
      header: ["STT", "Mã cơ sở", "Diện tích (m²)"],
      rows: [
        [
          { text: "1", number: false },
          { text: "TS-A1", number: false },
          { text: "700", number: true },
        ],
      ],
    },
  ],
  signature: ["TM. Ủy ban nhân dân", "Chủ tịch"],
  copies: ["Như trên", "Lưu: VT"],
};

/** Mọi chữ của tài liệu, ghép từ các đoạn chữ đã chia theo phông. */
function texts(node: unknown): string[] {
  if (Array.isArray(node)) return node.flatMap(texts);
  if (node && typeof node === "object") {
    const value = node as Record<string, unknown>;
    if (typeof value.text === "string") return [value.text];
    return Object.values(value).flatMap(texts);
  }
  return [];
}

const LETTERS = "aàảãáạăằẳẵắặâầẩẫấậbcdđeèẻẽéẹêềểễếệghiìỉĩíịklmnoòỏõóọôồổỗốộơờởỡớợpqrstuùủũúụưừửữứựvxyỳỷỹýỵ";

describe("tài liệu PDF", () => {
  it("khổ A4 đứng, lề trái 30, trên 20, phải 15, dưới 20 mm, chữ cỡ 14", () => {
    const document = reportDocument(REPORT);
    expect(document.pageSize).toBe("A4");
    expect(document.pageOrientation).toBe("portrait");
    expect(MARGINS.map((points) => Math.round((points * 25.4) / 72))).toEqual([30, 20, 15, 20]);
    expect(document.pageMargins).toBe(MARGINS);
    expect(document.defaultStyle).toMatchObject({ font: BASE_FAMILY, fontSize: 14 });
  });

  it("in quốc hiệu, tiêu ngữ, tên đơn vị in hoa và đúng số của văn bản đã điền", () => {
    const all = texts(reportDocument(REPORT).content).join("");
    for (const expected of [
      "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
      "Độc lập - Tự do - Hạnh phúc",
      "XÃ THANH ĐÔNG (TỈNH THANH LAM)",
      "Số: 12/BC-UBND",
      "Kính gửi: Ủy ban nhân dân tỉnh.",
      "1.000 m²",
      "420 m²",
      "TM. ỦY BAN NHÂN DÂN",
      "- Lưu: VT.",
    ]) {
      expect(all).toContain(expected);
    }
  });

  it("mọi chữ tiếng Việt, hoa và thường, có trong một tập phông đóng gói", () => {
    const missing = [...`${LETTERS}${LETTERS.toUpperCase()}0123456789.,;:()-/²`].filter((char) => !familyOf(char));
    expect(missing).toEqual([]);
    const all = texts(reportDocument(REPORT).content).join("");
    expect([...all].filter((char) => !familyOf(char))).toEqual([]);
  });

  it("chữ tách dấu được ghép lại trước khi chia phông", () => {
    const runs = fontRuns("Cộng");
    expect(runs.map((run) => run.text).join("")).toBe("Cộng");
    expect(runs.map((run) => run.font)).toEqual([BASE_FAMILY, "BeVietnamProVi", BASE_FAMILY]);
  });
});
