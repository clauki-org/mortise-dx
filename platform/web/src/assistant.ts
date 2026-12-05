// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của thành phần trợ lý: kiểu cấu hình theo contracts/assistant.schema.json, kiểm cấu hình lúc
// chạy, và lời gọi theo contracts/assistant.openapi.json. Mục menu chọn hỏi văn bản (`documents`, ADR 0021,
// /v1/assistant/questions, Assistant.tsx hiển thị) hay hỏi dữ liệu (`data`, ADR 0027 và ADR 0034: câu mẫu qua
// /v1/assistant/data-queries, câu gõ tự do qua /v1/assistant/data-questions; AssistantData.tsx hiển thị), hay cả hai
// (ADR 0099: câu gõ qua /v1/assistant/routed-questions, dịch vụ chọn đường; AssistantRouted.tsx hiển thị).

import { callApi } from "./api";

export type AssistantConfig = {
  intro: string;
  examples?: string[];
  /** Mã văn bản của gói, hay `unit`: kho tài liệu chung của đơn vị (ADR 0021, bổ sung 2026-12-05). */
  documents: string[] | "unit";
  /** Chỉ khi hỏi chữ nhận dạng của tệp (fileTexts.askFileConfig): bảng nối chứa tệp, không có trong cấu hình gói. */
  source?: string;
};

/** Câu mẫu của mục hỏi dữ liệu: bấm là chạy câu truy vấn viết sẵn, không qua mô hình. */
export type DataExample = { id: string; question: string; query: string };

/** Mục hỏi dữ liệu. Giao diện chỉ cần lời giới thiệu và câu mẫu; bảng, cột được phép do dịch vụ tự đọc từ mục menu. */
export type DataAssistantConfig = { intro: string; data: { examples: DataExample[] } };

/** Mục hỏi chung (ADR 0099): khai cả văn bản lẫn dữ liệu; câu mẫu văn bản hỏi văn bản, câu mẫu dữ liệu chạy ngay. */
export type RoutedConfig = AssistantConfig & DataAssistantConfig;

export type DataTable = { title: string; columns: { key: string; label: string }[]; rows: Record<string, Cell>[] };
export type Cell = string | number | boolean | null;

export type DataAnswer = {
  outcome: "data" | "refused";
  reason: string | null;
  query: string;
  tables: DataTable[];
  // Ba trường dưới null với câu mẫu (không qua mô hình); có giá trị với câu hỏi gõ tự do.
  model: ModelInfo | null;
  attempts: number | null;
  refused_by: "model" | "guard" | "hasura" | "rules" | null;
  // Năm trường dưới chỉ có giá trị khi dịch vụ chạy ASSISTANT_DATA_MODE=intents (ADR 0084, ADR 0100). Dịch vụ luôn gửi
  // (null ở chế độ khác); để tùy chọn ở đây cho dữ liệu kiểm thử của câu mẫu khỏi phải ghi lại. Nút hỏi lại hiện ở màn
  // hình hỏi chung (AssistantRoutedParts.tsx), mã luật và nguồn ở mục "Chi tiết" của nó (AssistantRoutedDetails.tsx).
  answer?: string | null;
  scope?: string | null;
  decision?: IntentDecision | null;
  evidence?: IntentEvidence | null;
  // Lời giải thích của mô hình, chỉ có khi qua bước kiểm (ADR 0100).
  explanation?: Explanation | null;
  /** Câu đầy đủ dịch vụ đã hỏi thay cho câu hỏi tiếp (ADR 0101); null khi hỏi nguyên văn. */
  understood_as?: string | null;
};

export type Rowset = "assigned_to_me" | "whole_unit" | "child_units" | "shared_with_unit";
// `unit`: tên đơn vị chọn ở lời hỏi lại của luật U2; dịch vụ luôn trả trường này, giao diện gửi lại nguyên nút.
export type IntentPin = { entity: string | null; rowset: Rowset | null; own_unit: boolean; unit?: string | null };
export type IntentDecision = {
  kind: "answer" | "K1" | "K2" | "K3";
  codes: string[];
  choices: { label: string; pin: IntentPin }[];
  askable: string[];
};
export type Explanation = { text: string; numbers: string[]; names: string[] };
export type IntentEvidence = { entity: string; rowset: Rowset; measure: string | null; filters: string[] };

export type Citation = {
  document_id: string;
  title: string;
  passage_id: string;
  label: string;
  sentence: string;
  /** Câu lấy từ chữ nhận dạng (OCR) của tệp tải lên, có thể sai so với bản gốc (ADR 0092). */
  ocr: boolean;
};

export type ModelInfo = {
  name: string;
  provider: "ollama" | "openai-compatible";
  location: "local" | "api";
  host: string | null;
};

export type Answer = {
  outcome: "answered" | "refused";
  answer: string | null;
  reason: string | null;
  citations: Citation[];
  // null khi dịch vụ từ chối mà không gọi mô hình.
  model: ModelInfo | null;
  /** Câu đầy đủ dịch vụ đã hỏi thay cho câu hỏi tiếp (ADR 0101); null khi hỏi nguyên văn. */
  understood_as?: string | null;
};

const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
// Giới hạn của contracts: mã văn bản tối đa 64 ký tự (assistant.schema.json), mỗi câu hỏi tối đa 50 văn bản
// (Question trong assistant.openapi.json). Cấu hình vượt thì không câu hỏi nào ở mục đó được trả lời, nên báo ngay;
// assistant.test.ts đối chiếu hai số với contracts/.
export const MAX_DOCUMENT_ID = 64;
export const MAX_DOCUMENTS = 50;

/**
 * Lỗi của cấu hình mà schema đã chặn ở `make check-fast`. Kiểm lại lúc chạy vì cấu hình là dữ liệu đọc từ CSDL: gói
 * cài từ ngoài repo không qua bước kiểm đó, và câu hỏi gửi đi với cấu hình hỏng chỉ nhận lỗi khó hiểu.
 */
export function configProblems(config: unknown): string[] {
  const value = (config ?? {}) as Partial<Record<keyof AssistantConfig | "data", unknown>>;
  const problems: string[] = [];
  if (typeof value.intro !== "string" || !value.intro.trim()) problems.push("thiếu lời giới thiệu (intro)");
  if (value.data !== undefined) {
    problems.push(...dataProblems(value.data));
    // Khai thêm documents là mục hỏi chung (ADR 0099), kiểm văn bản như mục hỏi văn bản bên dưới.
    if (value.documents === undefined) {
      if (value.examples !== undefined) problems.push("câu hỏi mẫu về văn bản (examples) chỉ dùng cùng documents");
      return problems;
    }
  }
  if (value.documents === "unit") {
    // Kho chung: văn bản đọc lúc hỏi, theo đơn vị của người hỏi, không có gì để kiểm ở đây.
  } else if (!Array.isArray(value.documents) || value.documents.length === 0)
    problems.push("thiếu danh sách văn bản được hỏi (documents)");
  else if (value.documents.length > MAX_DOCUMENTS)
    problems.push(`documents có tối đa ${MAX_DOCUMENTS} văn bản cho mỗi câu hỏi`);
  else if (!value.documents.every((id) => typeof id === "string" && id.length <= MAX_DOCUMENT_ID && SLUG.test(id)))
    problems.push(`mã văn bản trong documents phải là chữ thường, số, gạch ngang, tối đa ${MAX_DOCUMENT_ID} ký tự`);
  if (
    value.examples !== undefined &&
    !(Array.isArray(value.examples) && value.examples.every((e) => typeof e === "string"))
  )
    problems.push("examples phải là danh sách câu hỏi");
  return problems;
}

/**
 * Mô hình chạy ở đâu: qua API thì câu hỏi và phần prompt đi kèm rời máy chủ của bản cài (ADR 0021, ADR 0034), nên
 * ghi cả tên máy của API.
 */
export const modelWhere = (model: ModelInfo) =>
  model.location === "local" ? "chạy tại chỗ" : `qua API ${model.host ?? "bên ngoài"}`;

/** Dòng cho người hỏi văn bản biết câu trả lời đến từ mô hình nào và câu hỏi đã đi đâu. */
export function modelLine(model: ModelInfo): string {
  return `Trả lời bởi ${model.name}, ${modelWhere(model)}`;
}

/** Dòng cho người hỏi dữ liệu: mô hình chỉ viết câu truy vấn, dữ liệu trong bảng không qua mô hình. */
export function queryModelLine(model: ModelInfo): string {
  return `Câu truy vấn do ${model.name} viết, ${modelWhere(model)}`;
}

function dataProblems(data: unknown): string[] {
  const examples = (data as { examples?: unknown } | null)?.examples;
  const valid = (example: unknown) => {
    const { id, question, query } = (example ?? {}) as Record<string, unknown>;
    return (
      typeof id === "string" && typeof question === "string" && question.trim() !== "" && typeof query === "string"
    );
  };
  if (!Array.isArray(examples) || examples.length === 0) return ["thiếu câu mẫu của mục hỏi dữ liệu (data.examples)"];
  if (!examples.every(valid)) return ["mỗi câu mẫu trong data.examples cần id, question và query"];
  return [];
}

/** Mục menu hỏi dữ liệu hay hỏi văn bản: có khối `data` là hỏi dữ liệu. */
export const isDataConfig = (config: unknown): config is DataAssistantConfig =>
  typeof config === "object" && config !== null && "data" in config;

/** Mục hỏi chung: có cả khối `data` lẫn `documents` (ADR 0099). */
export const isRoutedConfig = (config: unknown): config is RoutedConfig =>
  isDataConfig(config) && "documents" in config;

/** Đường người hỏi chọn bằng nút đổi đường; dịch vụ trả thêm `unclear` khi chưa rõ câu hỏi thuộc đường nào. */
export type Route = "documents" | "data" | "both";

export type RoutedAnswer = {
  route: Route | "unclear";
  routed_by: "intent" | "fallback" | "user" | "item";
  documents: Answer | null;
  data: DataAnswer | null;
  /** Câu đầy đủ dịch vụ đã hỏi thay cho câu hỏi tiếp (ADR 0101), cho cả hai phần; null khi hỏi nguyên văn. */
  understood_as: string | null;
  /**
   * Đường mô hình chọn trước mà không có căn cứ; `route` khi đó là đường dịch vụ hỏi thêm (ADR 0099, bổ sung
   * 2026-12-05). Không bắt buộc: lượt đã lưu trước bản này không có trường đó.
   */
  fallback_from?: Route | "unclear" | null;
};

/** Một lần hỏi ở màn hình hỏi chung: câu hỏi, đường đã bấm (nếu có) và lựa chọn đã bấm ở lời hỏi lại K1 (nếu có). */
export type RoutedAsk = { question: string; route?: Route; pin?: IntentPin };

/**
 * Hỏi ở màn hình hỏi chung. Chỉ gửi gói và mục menu: văn bản được hỏi và bảng được phép do dịch vụ đọc từ mục menu, nên
 * giao diện không đổi được danh sách văn bản (khác `ask`, nơi mục hỏi văn bản gửi `documents`).
 */
export function askRouted(
  token: string | undefined,
  app: string,
  item: string,
  asked: RoutedAsk,
  conversationId?: string,
) {
  return callApi<RoutedAnswer>("/v1/assistant/routed-questions", token, {
    method: "POST",
    body: JSON.stringify({
      question: asked.question,
      app,
      item,
      route: asked.route ?? null,
      pin: asked.pin ?? null,
      conversation_id: conversationId,
    }),
  });
}

/**
 * Chạy câu truy vấn của một câu mẫu. Gửi gói và mục menu, không gửi bảng hay cột được phép: dịch vụ đọc chúng từ mục
 * menu bằng token người hỏi, nên giao diện không mở rộng được danh sách cho phép.
 */
export function runDataQuery(
  token: string | undefined,
  app: string,
  item: string,
  example: DataExample,
  conversationId?: string,
) {
  // Câu mẫu đã chạy được nhớ trong cuộc hội thoại (ADR 0101), để câu hỏi tiếp như "xe đó" hiểu theo nó.
  return callApi<DataAnswer>("/v1/assistant/data-queries", token, {
    method: "POST",
    body: JSON.stringify({
      question: example.question,
      app,
      item,
      query: example.query,
      conversation_id: conversationId,
    }),
  });
}

/**
 * Hỏi dữ liệu bằng câu gõ tự do: mô hình viết câu truy vấn, dịch vụ cho câu qua guard rồi chạy bằng token người hỏi.
 * Như câu mẫu, chỉ gửi gói và mục menu; bảng, cột được phép do dịch vụ đọc từ mục menu. `conversationId` cho dịch vụ
 * hiểu câu hỏi tiếp theo các câu trước của chính người hỏi (ADR 0101).
 */
export function askData(
  token: string | undefined,
  app: string,
  item: string,
  question: string,
  conversationId?: string,
) {
  return callApi<DataAnswer>("/v1/assistant/data-questions", token, {
    method: "POST",
    body: JSON.stringify({ question, app, item, conversation_id: conversationId }),
  });
}

/**
 * Gửi câu hỏi. `app` là gói của mục menu: văn bản được hỏi thuộc gói đó (hay `core` cho văn bản mẫu của lõi).
 * `conversationId` cho dịch vụ hiểu câu hỏi tiếp theo các câu trước của chính người hỏi (ADR 0101).
 */
export function ask(
  token: string | undefined,
  app: string,
  config: AssistantConfig,
  question: string,
  conversationId?: string,
) {
  return callApi<Answer>("/v1/assistant/questions", token, {
    method: "POST",
    body: JSON.stringify({
      question,
      app,
      documents: config.documents,
      source: config.source,
      conversation_id: conversationId,
    }),
  });
}
