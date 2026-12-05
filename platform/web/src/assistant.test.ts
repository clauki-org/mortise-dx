// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cấu hình của thành phần trợ lý lúc chạy: cấu hình đọc từ CSDL, nên sai dạng thì báo lý do thay vì gửi câu hỏi.
// Kiểu Answer, Citation, ModelInfo và các giới hạn viết tay theo contracts/; ở đây đối chiếu với chính tệp hợp đồng để
// sửa hợp đồng mà quên sửa giao diện thì kiểm thử báo. Dòng ghi mô hình (modelLine) kiểm cả hai nơi chạy.

import { afterEach, describe, expect, it, vi } from "vitest";
// ?raw: TypeScript chỉ thấy một chuỗi, không đọc tệp, nên `npm run build` trong Dockerfile (chỉ có platform/web) vẫn
// chạy; Vitest đọc tệp thật trong repo.
import openapiText from "../../../contracts/assistant.openapi.json?raw";
import configText from "../../../contracts/assistant.schema.json?raw";
import {
  type Answer,
  askData,
  type Citation,
  configProblems,
  type DataAnswer,
  type DataTable,
  isDataConfig,
  isRoutedConfig,
  MAX_DOCUMENT_ID,
  MAX_DOCUMENTS,
  type ModelInfo,
  modelLine,
  queryModelLine,
} from "./assistant";

describe("configProblems", () => {
  it("nhận cấu hình đúng hợp đồng", () => {
    expect(configProblems({ intro: "Hỏi", examples: ["Câu mẫu?"], documents: ["doc-a", "doc-b"] })).toEqual([]);
  });

  it("nhận kho tài liệu chung của đơn vị, không nhận chữ khác", () => {
    expect(configProblems({ intro: "Hỏi", documents: "unit" })).toEqual([]);
    expect(configProblems({ intro: "Hỏi", documents: "all" })).toEqual([
      "thiếu danh sách văn bản được hỏi (documents)",
    ]);
  });

  it("báo thiếu intro và documents", () => {
    expect(configProblems({})).toEqual([
      "thiếu lời giới thiệu (intro)",
      "thiếu danh sách văn bản được hỏi (documents)",
    ]);
  });

  it("báo mã văn bản không đúng dạng và examples không phải danh sách", () => {
    expect(configProblems({ intro: "Hỏi", documents: ["Doc A"], examples: "Câu mẫu?" })).toEqual([
      "mã văn bản trong documents phải là chữ thường, số, gạch ngang, tối đa 64 ký tự",
      "examples phải là danh sách câu hỏi",
    ]);
  });

  it("báo vượt giới hạn số văn bản và độ dài mã văn bản", () => {
    const many = Array.from({ length: MAX_DOCUMENTS + 1 }, (_, i) => `doc-${i}`);
    expect(configProblems({ intro: "Hỏi", documents: many })).toEqual([
      "documents có tối đa 50 văn bản cho mỗi câu hỏi",
    ]);
    expect(configProblems({ intro: "Hỏi", documents: many.slice(0, MAX_DOCUMENTS) })).toEqual([]);
    expect(configProblems({ intro: "Hỏi", documents: ["a".repeat(MAX_DOCUMENT_ID + 1)] })).toEqual([
      "mã văn bản trong documents phải là chữ thường, số, gạch ngang, tối đa 64 ký tự",
    ]);
    expect(configProblems({ intro: "Hỏi", documents: ["a".repeat(MAX_DOCUMENT_ID)] })).toEqual([]);
  });
});

describe("modelLine", () => {
  it("ghi tên mô hình và chạy tại chỗ khi dùng Ollama", () => {
    expect(modelLine({ name: "qwen3.5:4b", provider: "ollama", location: "local", host: null })).toBe(
      "Trả lời bởi qwen3.5:4b, chạy tại chỗ",
    );
  });

  it("ghi tên máy của API khi câu hỏi đi qua API", () => {
    const model: ModelInfo = {
      name: "model-x",
      provider: "openai-compatible",
      location: "api",
      host: "llm.example.test",
    };
    expect(modelLine(model)).toBe("Trả lời bởi model-x, qua API llm.example.test");
  });

  it("câu hỏi dữ liệu ghi mô hình là người viết câu truy vấn", () => {
    expect(queryModelLine({ name: "qwen3.5:4b", provider: "ollama", location: "local", host: null })).toBe(
      "Câu truy vấn do qwen3.5:4b viết, chạy tại chỗ",
    );
  });
});

describe("configProblems với mục hỏi dữ liệu", () => {
  const example = { id: "a", question: "Có gì?", query: "{ t(limit: 1) { c } }" };

  it("nhận cấu hình đúng hợp đồng và nhận ra mục hỏi dữ liệu", () => {
    const config = { intro: "Hỏi", data: { max_rows: 5, sources: [], examples: [example] } };
    expect(configProblems(config)).toEqual([]);
    expect(isDataConfig(config)).toBe(true);
    expect(isDataConfig({ intro: "Hỏi", documents: ["a"] })).toBe(false);
  });

  it("khai cả data lẫn documents là mục hỏi chung, kiểm cả hai phần", () => {
    const routed = { intro: "Hỏi", documents: ["a"], examples: ["Câu?"], data: { examples: [example] } };
    expect(configProblems(routed)).toEqual([]);
    expect(isRoutedConfig(routed)).toBe(true);
    expect(isRoutedConfig({ intro: "Hỏi", data: { examples: [example] } })).toBe(false);
    expect(configProblems({ ...routed, documents: [] })).toEqual(["thiếu danh sách văn bản được hỏi (documents)"]);
  });

  it("báo câu mẫu văn bản ở mục chỉ hỏi dữ liệu và câu mẫu thiếu trường", () => {
    expect(configProblems({ intro: "Hỏi", examples: ["Câu?"], data: { examples: [example] } })).toEqual([
      "câu hỏi mẫu về văn bản (examples) chỉ dùng cùng documents",
    ]);
    expect(configProblems({ intro: "Hỏi", data: { examples: [{ id: "a", question: " " }] } })).toEqual([
      "mỗi câu mẫu trong data.examples cần id, question và query",
    ]);
    expect(configProblems({ intro: "Hỏi", data: {} })).toEqual(["thiếu câu mẫu của mục hỏi dữ liệu (data.examples)"]);
  });
});

type Shape = { required: string[]; properties: Record<string, { enum?: string[]; maxItems?: number }> };

describe("hợp đồng", () => {
  const schemas: Record<"Answer" | "Citation" | "ModelInfo" | "Question", Shape> =
    JSON.parse(openapiText).components.schemas;
  const configSchema = JSON.parse(configText);
  // Đối tượng mang đúng kiểu: TypeScript buộc đủ mọi trường và không cho trường thừa, nên khóa của nó là các trường
  // của kiểu.
  const citation: Citation = { document_id: "d", title: "t", passage_id: "p", label: "l", sentence: "s", ocr: false };
  const model: ModelInfo = { name: "m", provider: "ollama", location: "local", host: null };
  const answer: Answer = {
    outcome: "answered",
    answer: "a",
    reason: null,
    citations: [citation],
    model,
    understood_as: null,
  };
  const outcomes = { answered: true, refused: true } satisfies Record<Answer["outcome"], true>;
  const providers = { ollama: true, "openai-compatible": true } satisfies Record<ModelInfo["provider"], true>;
  const locations = { local: true, api: true } satisfies Record<ModelInfo["location"], true>;

  it("Citation và Answer có đúng các trường của OpenAPI", () => {
    expect(Object.keys(citation).sort()).toEqual(Object.keys(schemas.Citation.properties).sort());
    expect(Object.keys(citation).sort()).toEqual([...schemas.Citation.required].sort());
    expect(Object.keys(answer).sort()).toEqual(Object.keys(schemas.Answer.properties).sort());
    expect(Object.keys(answer).sort()).toEqual([...schemas.Answer.required].sort());
    expect(Object.keys(outcomes).sort()).toEqual([...(schemas.Answer.properties.outcome?.enum ?? [])].sort());
  });

  it("ModelInfo có đúng các trường và giá trị của OpenAPI", () => {
    expect(Object.keys(model).sort()).toEqual(Object.keys(schemas.ModelInfo.properties).sort());
    expect(Object.keys(model).sort()).toEqual([...schemas.ModelInfo.required].sort());
    expect(Object.keys(providers).sort()).toEqual([...(schemas.ModelInfo.properties.provider?.enum ?? [])].sort());
    expect(Object.keys(locations).sort()).toEqual([...(schemas.ModelInfo.properties.location?.enum ?? [])].sort());
  });

  it("DataAnswer và DataTable có đúng các trường của OpenAPI", () => {
    const data: Record<"DataAnswer" | "DataTable" | "DataColumn", Shape> = JSON.parse(openapiText).components.schemas;
    const table: DataTable = { title: "t", columns: [{ key: "k", label: "l" }], rows: [] };
    const result: DataAnswer = {
      outcome: "data",
      reason: null,
      query: "{ }",
      tables: [table],
      model: null,
      attempts: null,
      refused_by: null,
      answer: null,
      scope: null,
      decision: null,
      evidence: null,
      explanation: null,
      understood_as: null,
    };
    const dataOutcomes = { data: true, refused: true } satisfies Record<DataAnswer["outcome"], true>;
    const refusers = { model: true, guard: true, hasura: true, rules: true } satisfies Record<
      NonNullable<DataAnswer["refused_by"]>,
      true
    >;
    expect(Object.keys(result).sort()).toEqual([...data.DataAnswer.required].sort());
    expect(Object.keys(table).sort()).toEqual([...data.DataTable.required].sort());
    expect(Object.keys(table.columns[0] ?? {}).sort()).toEqual([...data.DataColumn.required].sort());
    expect(Object.keys(dataOutcomes).sort()).toEqual([...(data.DataAnswer.properties.outcome?.enum ?? [])].sort());
    const refusedBy = data.DataAnswer.properties.refused_by as { anyOf: { enum?: string[] }[] } | undefined;
    expect(Object.keys(refusers).sort()).toEqual([...(refusedBy?.anyOf[0]?.enum ?? [])].sort());
  });

  it("giới hạn của configProblems khớp hợp đồng", () => {
    // `documents` là danh sách mã hay `unit` (kho tài liệu chung); trần số văn bản nằm ở nhánh danh sách.
    const documents = schemas.Question.properties.documents as { anyOf: { type: string; maxItems?: number }[] };
    expect(MAX_DOCUMENTS).toBe(documents.anyOf.find((branch) => branch.type === "array")?.maxItems);
    expect(configSchema.properties.documents.maxItems).toBe(MAX_DOCUMENTS);
    expect(MAX_DOCUMENT_ID).toBe(configSchema.properties.documents.items.maxLength);
  });
});

describe("askData", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("gửi mã cuộc hội thoại để câu hỏi tiếp hiểu theo câu trước (ADR 0101)", async () => {
    const fetch = vi.fn(async (_path: string, _init?: RequestInit) => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetch);
    await askData("t", "xe-cong", "ask", "Xe đó sẵn sàng chưa?", "c-1");
    expect(JSON.parse(String(fetch.mock.calls[0]?.[1]?.body))).toEqual({
      question: "Xe đó sẵn sàng chưa?",
      app: "xe-cong",
      item: "ask",
      conversation_id: "c-1",
    });
  });
});
