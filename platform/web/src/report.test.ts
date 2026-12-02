// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử thành phần báo cáo (ADR 0103): điền chỗ {nguồn.cột}, số kiểu Việt Nam, ngày theo cách ghi của văn bản hành
// chính, và mọi đường thiếu số (nguồn lỗi, không có dòng, ô trống, nguồn chưa khai) đều không ra văn bản.

import { describe, expect, it } from "vitest";
import {
  fillReport,
  fillText,
  formatValue,
  numberText,
  placeDateText,
  type ReportConfig,
  type SourceResult,
  sourceQuery,
} from "./report";

const CONFIG: ReportConfig = {
  title: "Báo cáo thử",
  file_name: "bao-cao-thu",
  issuer_above: "Ủy ban nhân dân",
  number_suffix: "/BC-UBND",
  kind: "Báo cáo",
  subject: "Rà soát diện tích",
  recipients: ["Cấp trên"],
  sources: [
    { id: "summary", field: "app_x_area_summary", rows: "one", fields: ["in_use_m2", "excess_m2"] },
    {
      id: "items",
      field: "app_x_items",
      rows: "many",
      fields: ["code", "area"],
      where: { field: "status", equals: "in_use" },
      order_by: [{ column: "code" }],
    },
  ],
  body: [
    { paragraph: "Đang dùng {summary.in_use_m2} m², vượt định mức {summary.excess_m2} m²." },
    {
      table: {
        source: "items",
        numbered: true,
        columns: [
          { field: "code", label: "Mã" },
          { field: "area", label: "Diện tích" },
        ],
        empty: "Không có cơ sở.",
      },
    },
  ],
  signature: { lines: ["Chủ tịch"] },
  copies: ["Như trên", "Lưu: VT"],
};

const INPUTS = { issuer: "Xã Thanh Đông", number: "12", place: "Thanh Đông", date: "2026-12-02" };
const RESULTS: Record<string, SourceResult> = {
  summary: { rows: [{ in_use_m2: 1000, excess_m2: 420 }] },
  items: {
    rows: [
      { code: "001", area: 700 },
      { code: "TS-A2", area: 300.5 },
    ],
  },
};

describe("số và ngày", () => {
  it("viết số theo kiểu Việt Nam, giữ chữ nguyên văn", () => {
    expect(formatValue(1000)).toBe("1.000");
    expect(formatValue(1234567.25)).toBe("1.234.567,25");
    expect(formatValue(0)).toBe("0");
    // Mã toàn chữ số là chữ: đổi sang số sẽ mất số 0 ở đầu.
    expect(formatValue("001")).toBe("001");
  });

  it("ghi ngày thêm số 0 cho ngày dưới 10 và tháng 1, 2", () => {
    expect(placeDateText("Thanh Đông", "2026-12-02")).toBe("Thanh Đông, ngày 02 tháng 12 năm 2026");
    expect(placeDateText("Thanh Đông", "2026-02-15")).toBe("Thanh Đông, ngày 15 tháng 02 năm 2026");
    expect(placeDateText("Thanh Đông", "2026-03-15")).toBe("Thanh Đông, ngày 15 tháng 3 năm 2026");
    expect(placeDateText("", "2026-12-02")).toBe("............, ngày 02 tháng 12 năm 2026");
    expect(placeDateText("Thanh Đông", "")).toBe("");
  });

  it("ghi số văn bản, để chỗ trống khi chưa gõ", () => {
    expect(numberText("12", "/BC-UBND")).toBe("Số: 12/BC-UBND");
    expect(numberText("  ", "/BC-UBND")).toMatch(/^Số:  +\/BC-UBND$/);
  });
});

describe("chỗ điền", () => {
  it("điền số của nguồn một dòng", () => {
    const filled = fillText("Vượt {summary.excess_m2} m².", { summary: { excess_m2: 420 } });
    expect(filled).toEqual({ text: "Vượt 420 m².", problems: [] });
  });

  it("báo ô trống thay vì in chỗ trống", () => {
    const filled = fillText("Vượt {summary.excess_m2} m².", { summary: { excess_m2: null } });
    expect(filled.problems).toEqual([
      'Nguồn "summary" không có giá trị ở cột excess_m2 cho chỗ điền {summary.excess_m2}.',
    ]);
  });

  it("báo nguồn không khai", () => {
    const filled = fillText("Có {other.total}.", {});
    expect(filled.problems).toEqual(['Chỗ điền {other.total} nhắc nguồn "other" mà mẫu không khai một dòng.']);
  });
});

describe("câu truy vấn", () => {
  it("đọc đúng cột, lọc và xếp trong biến, xin thừa một dòng", () => {
    expect(sourceQuery(CONFIG.sources[0] as never).variables).toEqual({ where: {}, order_by: [], limit: 2 });
    const many = sourceQuery(CONFIG.sources[1] as never);
    expect(many.query).toContain("rows: app_x_items(where: $where, order_by: $order_by, limit: $limit) { code area }");
    expect(many.variables).toEqual({ where: { status: { _eq: "in_use" } }, order_by: [{ code: "asc" }], limit: 201 });
  });
});

describe("điền mẫu", () => {
  it("điền đủ phần đầu, đoạn văn và bảng", () => {
    const { report, problems } = fillReport(CONFIG, RESULTS, INPUTS);
    expect(problems).toEqual([]);
    expect(report?.issuer).toBe("Xã Thanh Đông");
    expect(report?.number).toBe("Số: 12/BC-UBND");
    expect(report?.placeDate).toBe("Thanh Đông, ngày 02 tháng 12 năm 2026");
    expect(report?.body[0]).toEqual({ kind: "paragraph", text: "Đang dùng 1.000 m², vượt định mức 420 m²." });
    expect(report?.body[1]).toEqual({
      kind: "table",
      header: ["STT", "Mã", "Diện tích"],
      rows: [
        [
          { text: "1", number: false },
          { text: "001", number: false },
          { text: "700", number: true },
        ],
        [
          { text: "2", number: false },
          { text: "TS-A2", number: false },
          { text: "300,5", number: true },
        ],
      ],
    });
  });

  it("bảng không có dòng nào vẫn ra văn bản, ghi câu của mẫu", () => {
    const { report } = fillReport(CONFIG, { ...RESULTS, items: { rows: [] } }, INPUTS);
    expect(report?.body[1]).toMatchObject({ kind: "table", rows: [], empty: "Không có cơ sở." });
  });

  it("nguồn bị từ chối thì không ra văn bản, chỉ báo một lần", () => {
    const error = 'Không đọc được nguồn "summary" bằng vai trò user: field not found.';
    const filled = fillReport(CONFIG, { ...RESULTS, summary: { error } }, INPUTS);
    expect(filled.report).toBeUndefined();
    expect(filled.problems).toEqual([error]);
  });

  it("nguồn thiếu hẳn trong kết quả thì không ra văn bản", () => {
    const filled = fillReport(CONFIG, { items: RESULTS.items }, INPUTS);
    expect(filled.report).toBeUndefined();
    expect(filled.problems).toEqual([
      'Chưa đọc được số liệu của báo cáo. Tải lại trang rồi thử lại. Chi tiết: nguồn "summary".',
    ]);
  });

  it("nguồn một dòng không có dòng nào thì không ra văn bản", () => {
    const filled = fillReport(CONFIG, { ...RESULTS, summary: { rows: [] } }, INPUTS);
    expect(filled.report).toBeUndefined();
    expect(filled.problems[0]).toContain("không có dòng nào");
  });

  it("ô trống của chỗ điền thì không ra văn bản", () => {
    const filled = fillReport(CONFIG, { ...RESULTS, summary: { rows: [{ in_use_m2: 1000 }] } }, INPUTS);
    expect(filled.report).toBeUndefined();
    expect(filled.problems).toEqual([
      'Nguồn "summary" không có giá trị ở cột excess_m2 cho chỗ điền {summary.excess_m2}.',
    ]);
  });

  it("thiếu tên đơn vị hay ngày ban hành thì không ra văn bản", () => {
    const filled = fillReport(CONFIG, RESULTS, { issuer: "", number: "", place: " ", date: "" });
    expect(filled.problems).toEqual(["Chưa đọc được tên đơn vị của bạn.", "Chưa chọn ngày ban hành."]);
  });
});
