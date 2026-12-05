// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách màn hình hỏi chung (ADR 0099) hiện kết quả: phần nào hiện, phần nào chỉ ghi trong "Chi tiết" (arrange),
// nút đổi đường, dòng phạm vi đứng trước câu theo mẫu, mục "Chi tiết" đóng sẵn có đường đã hỏi, mô hình, mã luật và
// câu truy vấn, nút hỏi lại của K1, điều hỏi được của K3, câu trích văn bản kèm ghi chú chữ nhận dạng và dòng "quy định
// chung" khi đứng cạnh số liệu. Dựng ra HTML bằng react-dom/server, không cần trình duyệt.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { withoutScope } from "./AssistantIntent";
import { arrange, fallbackLine, GENERAL_RULE, NO_BASIS, RoutedResult, reask } from "./AssistantRoutedParts";
import type { Answer, DataAnswer, IntentDecision, RoutedAnswer } from "./assistant";

const SCOPE = "Phạm vi: Đơn vị A, toàn đơn vị.";
const DATA: DataAnswer = {
  outcome: "data",
  reason: null,
  query: "{ t(limit: 1) { n } }",
  tables: [],
  model: null,
  attempts: 1,
  refused_by: null,
  answer: `${SCOPE}\nSố bản ghi: 2.`,
  scope: SCOPE,
  decision: { kind: "answer", codes: ["A2"], choices: [], askable: [] },
  evidence: { entity: "Bản ghi", rowset: "whole_unit", measure: "Số bản ghi", filters: ["Trạng thái: Mở"] },
};
const DOCUMENTS: Answer = {
  outcome: "answered",
  answer: "Tối đa 14 ngày.",
  reason: null,
  citations: [
    { document_id: "d", title: "Quy chế", passage_id: "p", label: "Điều 1", sentence: "Tối đa 14 ngày.", ocr: true },
  ],
  model: null,
};

function refused(decision: IntentDecision, reason: string): DataAnswer {
  return { ...DATA, outcome: "refused", reason, query: "", answer: null, scope: null, evidence: null, decision };
}

const CLOSED_DETAILS = /<details(?![^>]* open)[^>]*><summary[^>]*>Chi tiết<\/summary>/;
const MODEL = { name: "model-x", provider: "openai-compatible", location: "api", host: "llm.example.test" } as const;
const NO_DOCUMENT: Answer = {
  outcome: "refused",
  answer: null,
  reason: "Không có đoạn đủ gần.",
  citations: [],
  model: null,
};
const MODEL_REFUSED: DataAnswer = {
  ...DATA,
  outcome: "refused",
  query: "",
  model: MODEL,
  refused_by: "model",
  answer: null,
  scope: null,
  decision: null,
  evidence: null,
};

type Shown = Omit<RoutedAnswer, "understood_as"> & Partial<Pick<RoutedAnswer, "understood_as">>;

function render(shown: Shown): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <RoutedResult
        answer={{ understood_as: null, ...shown }}
        question="Hỏi gì?"
        offered={["documents", "data", "both"]}
        onAsk={() => undefined}
        busy={false}
      />
    </MantineProvider>,
  );
}

describe("RoutedResult", () => {
  it("cả hai đường: dòng phạm vi đứng trước câu theo mẫu, văn bản ghi là quy định chung", () => {
    const html = render({ route: "both", routed_by: "intent", data: DATA, documents: DOCUMENTS });
    expect(html).toContain("Đã hỏi trong văn bản và dữ liệu: trợ lý chọn theo ý câu hỏi.");
    // Đường đã hỏi là chữ kỹ thuật: nằm trong "Chi tiết" đóng sẵn, sau câu trả lời.
    expect(html.indexOf("Đã hỏi trong")).toBeGreaterThan(html.indexOf("<details"));
    expect(html.indexOf(SCOPE)).toBeLessThan(html.indexOf("Số bản ghi: 2."));
    // Dòng phạm vi chỉ hiện một lần, không lặp lại trong câu theo mẫu.
    expect(html.split(SCOPE)).toHaveLength(2);
    expect(html).toContain(GENERAL_RULE);
    expect(html).toContain("chữ nhận dạng từ ảnh, có thể sai so với bản gốc");
    // Nút đổi đường chỉ cho đường khác đường đã đi.
    expect(html).toContain("Hỏi trong văn bản</span>");
    expect(html).not.toContain("Hỏi cả hai</span>");
  });

  it("Chi tiết đóng sẵn, có mã luật, nguồn, tập dòng và câu truy vấn đã dựng", () => {
    const html = render({ route: "data", routed_by: "user", data: DATA, documents: null });
    expect(html).toMatch(CLOSED_DETAILS);
    expect(html).toContain("Câu truy vấn đã chạy");
    expect(html).toContain("A2: đổi sang nguồn khác có cùng số đo");
    expect(html).toContain("Nguồn: Bản ghi; tập dòng: cả đơn vị; số đo: Số bản ghi; lọc: Trạng thái: Mở");
    expect(html).toContain(DATA.query);
    expect(html).not.toContain(GENERAL_RULE);
  });

  it("K1 hiện lời hỏi lại kèm nút cho từng lựa chọn", () => {
    const pin = { entity: null, rowset: "assigned_to_me" as const, own_unit: false };
    const decision = {
      kind: "K1" as const,
      codes: ["R1"],
      choices: [{ label: "Chỉ dòng giao cho bạn", pin }],
      askable: [],
    };
    const html = render({
      route: "unclear",
      routed_by: "intent",
      data: refused(decision, "Trợ lý chưa chắc bạn hỏi trong phạm vi nào."),
      documents: null,
    });
    expect(html).toContain("Trợ lý chưa chắc bạn hỏi trong phạm vi nào.");
    expect(html).toContain("Chỉ dòng giao cho bạn</span>");
    expect(html).toContain("Hỏi trong văn bản</span>");
  });

  it("K3 kèm điều hỏi được; K2 chỉ có lời cố định", () => {
    const k3 = { kind: "K3" as const, codes: ["V2"], choices: [], askable: ["Bản ghi"] };
    const html = render({ route: "data", routed_by: "intent", data: refused(k3, "Chưa hỗ trợ."), documents: null });
    expect(html).toContain("Hỏi được về:");
    expect(html).toMatch(/<li[^>]*>(<[^>]+>)*Bản ghi</);
    const k2 = { kind: "K2" as const, codes: ["U1"], choices: [], askable: [] };
    const other = render({ route: "data", routed_by: "intent", data: refused(k2, "Ngoài phạm vi."), documents: null });
    expect(other).toContain("Ngoài phạm vi.");
    expect(other).not.toContain("Hỏi được về:");
  });

  it("hỏi cả hai mà phần dữ liệu bị từ chối: chỉ hiện phần văn bản, lý do nằm trong Chi tiết", () => {
    const k1 = { kind: "K1" as const, codes: ["V3"], choices: [], askable: [] };
    const html = render({ route: "both", routed_by: "intent", data: refused(k1, "Chưa rõ."), documents: DOCUMENTS });
    expect(html).not.toContain(">Số liệu</h2>");
    expect(html).toContain(">Văn bản</h2>");
    const details = html.slice(html.indexOf("<details"));
    expect(details).toContain("Phần dữ liệu: trợ lý không trả lời. Chưa rõ.");
    expect(html).not.toContain("Trợ lý không trả lời phần dữ liệu");
    // Hỏi lại riêng phần dữ liệu là nút đổi đường của bong bóng.
    expect(html).toContain("Hỏi trong dữ liệu</span>");
  });

  it("mọi đường đều từ chối, không có quyết định của bộ luật: một câu, nút đổi đường, lý do trong Chi tiết", () => {
    const html = render({ route: "both", routed_by: "user", data: MODEL_REFUSED, documents: NO_DOCUMENT });
    expect(html).toContain(NO_BASIS);
    expect(html).not.toContain('role="alert"');
    expect(html).not.toContain(">Số liệu</h2>");
    expect(html).not.toContain(">Văn bản</h2>");
    expect(html).toContain("Hỏi trong văn bản</span>");
    expect(html).toContain("Hỏi trong dữ liệu</span>");
    expect(html).toMatch(CLOSED_DETAILS);
    const details = html.slice(html.indexOf("<details"));
    expect(details).toContain("Phần văn bản: trợ lý không trả lời. Không có đoạn đủ gần.");
    expect(details).toContain("Phần dữ liệu: trợ lý không trả lời. Mô hình không viết câu truy vấn");
    expect(details).toContain("Câu truy vấn do model-x viết, qua API llm.example.test.");
  });

  it("văn bản trước khi không dịch ý định: dòng đường nói cách đổi sang dữ liệu", () => {
    const html = render({ route: "documents", routed_by: "fallback", data: null, documents: DOCUMENTS });
    expect(html).toContain("câu hỏi về số liệu thì bấm hỏi trong dữ liệu");
    expect(html).toContain("Hỏi trong dữ liệu</span>");
  });
});

describe("arrange", () => {
  const k2 = refused({ kind: "K2", codes: ["U1"], choices: [], askable: [] }, "Ngoài phạm vi.");
  it("phần trả lời được hiện, phần bị từ chối chỉ ghi trong Chi tiết", () => {
    expect(
      arrange({ route: "both", routed_by: "intent", data: DATA, documents: NO_DOCUMENT, understood_as: null }),
    ).toEqual({ shown: ["data"], folded: ["documents"], noBasis: false });
  });
  it("mọi phần từ chối không theo bộ luật: gộp thành một câu", () => {
    const both = { route: "both", routed_by: "user", data: MODEL_REFUSED, documents: NO_DOCUMENT, understood_as: null };
    expect(arrange(both as RoutedAnswer)).toEqual({ shown: [], folded: ["data", "documents"], noBasis: true });
    const documents = {
      route: "documents",
      routed_by: "fallback",
      data: null,
      documents: NO_DOCUMENT,
      understood_as: null,
    };
    expect(arrange(documents as RoutedAnswer)).toEqual({ shown: [], folded: ["documents"], noBasis: true });
  });
  it("guard từ chối: phần dữ liệu vẫn hiện, Chi tiết mở sẵn với câu bị từ chối", () => {
    const guard: DataAnswer = {
      ...MODEL_REFUSED,
      refused_by: "guard",
      reason: "Bảng x không được phép.",
      query: "{ x }",
    };
    const answer = { route: "both", routed_by: "user", data: guard, documents: NO_DOCUMENT, understood_as: null };
    expect(arrange(answer as RoutedAnswer)).toEqual({ shown: ["data"], folded: ["documents"], noBasis: false });
    const html = render(answer as RoutedAnswer);
    expect(html).not.toContain(NO_BASIS);
    expect(html).toContain("Bảng x không được phép.");
    expect(html).toMatch(/<details[^>]* open[^>]*><summary[^>]*>Chi tiết<\/summary>/);
    expect(html).toContain("Câu truy vấn bị từ chối");
  });

  it("từ chối theo bộ luật (K1, K2, K3) vẫn hiện, vì có lý do về quyền và nút lựa chọn", () => {
    expect(arrange({ route: "data", routed_by: "intent", data: k2, documents: null, understood_as: null })).toEqual({
      shown: ["data"],
      folded: [],
      noBasis: false,
    });
    const html = render({ route: "both", routed_by: "intent", data: k2, documents: NO_DOCUMENT });
    expect(html).toContain("Trợ lý không trả lời phần dữ liệu");
    expect(html).toContain("Ngoài phạm vi.");
    expect(html).not.toContain(NO_BASIS);
  });
});

describe("hội thoại và lời giải thích", () => {
  it("hiện câu đã hiểu và lời giải thích đã kiểm của phần dữ liệu", () => {
    const explanation = { text: "Con số 2 là mọi bản ghi của Đơn vị A.", numbers: ["2"], names: ["Đơn vị A"] };
    const html = render({
      route: "data",
      routed_by: "intent",
      data: { ...DATA, explanation },
      documents: null,
      understood_as: "Đơn vị A có bao nhiêu bản ghi?",
    });
    expect(html).toContain("Hiểu là: Đơn vị A có bao nhiêu bản ghi?");
    expect(html).toContain("Giải thích của mô hình (đã kiểm số và tên với câu trả lời): Con số 2 là mọi bản ghi");
    expect(html.indexOf("Số bản ghi: 2.")).toBeLessThan(html.indexOf("Giải thích của mô hình"));
  });

  it("nút hỏi lại gửi câu đã hiểu, không gửi câu hỏi tiếp đã gõ", () => {
    const pin = { entity: null, rowset: "assigned_to_me" as const, own_unit: false };
    const answer: RoutedAnswer = {
      route: "data",
      routed_by: "intent",
      data: DATA,
      documents: null,
      understood_as: "Câu đầy đủ?",
    };
    expect(reask(answer, "Còn thì sao?", { pin })).toEqual({ question: "Câu đầy đủ?", pin });
    expect(reask({ ...answer, understood_as: null }, "Câu gõ?", { route: "documents" })).toEqual({
      question: "Câu gõ?",
      route: "documents",
    });
  });
});

describe("hỏi thêm đường kia khi đường đã chọn không có căn cứ", () => {
  it("văn bản không có căn cứ, số liệu trả lời: dòng nói đường nào trả lời, lý do văn bản trong Chi tiết", () => {
    const html = render({
      route: "data",
      routed_by: "intent",
      fallback_from: "documents",
      data: DATA,
      documents: NO_DOCUMENT,
    });
    expect(html).toContain("Không có trong văn bản; trả lời từ số liệu.");
    expect(html).toContain("Đã hỏi trong dữ liệu: trợ lý hỏi trong văn bản trước nhưng không có căn cứ");
    expect(html).toContain("Phần văn bản: trợ lý không trả lời.");
    expect(html).not.toContain(NO_BASIS);
    expect(html).not.toContain(GENERAL_RULE);
  });

  it("số liệu không có căn cứ, văn bản trả lời; phần hỏi thêm chỉ là lời hỏi lại thì không nói đã trả lời", () => {
    const k1 = { kind: "K1" as const, codes: ["V3"], choices: [], askable: [] };
    const fromData = {
      route: "documents",
      routed_by: "intent",
      fallback_from: "unclear",
      understood_as: null,
    } as const;
    expect(fallbackLine({ ...fromData, data: refused(k1, "Chưa rõ."), documents: DOCUMENTS })).toBe(
      "Không có trong số liệu; trả lời từ văn bản.",
    );
    const r2 = { kind: "K1" as const, codes: ["R2"], choices: [], askable: [] };
    const asked = { route: "data", routed_by: "intent", fallback_from: "documents", understood_as: null } as const;
    expect(fallbackLine({ ...asked, data: refused(r2, "Chưa chắc."), documents: NO_DOCUMENT })).toBe(
      "Không có trong văn bản; đã hỏi trong số liệu.",
    );
    // Không hỏi thêm, hay lượt đã lưu trước khi có trường này: không có dòng.
    expect(fallbackLine({ route: "data", routed_by: "intent", data: DATA, documents: null, understood_as: null })).toBe(
      null,
    );
  });
});

describe("withoutScope", () => {
  it("bỏ dòng phạm vi ở đầu câu theo mẫu, giữ nguyên câu không có nó", () => {
    expect(withoutScope(DATA)).toBe("Số bản ghi: 2.");
    expect(withoutScope({ ...DATA, scope: null })).toBe(DATA.answer);
  });
});
