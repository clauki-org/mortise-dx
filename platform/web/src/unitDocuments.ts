// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của trang "Văn bản của trợ lý" (ADR 0118): gọi các đường /v1/assistant/documents của dịch vụ
// trợ lý (contracts/assistant.openapi.json), nhãn nguồn và trạng thái, kiểm tệp trước khi gửi. Dịch vụ kiểm lại mọi
// thứ theo nội dung tệp và lấy đơn vị từ token; kiểm ở đây chỉ để người dùng biết lỗi trước khi chờ tải lên.

import { ApiError, callApi } from "./api";

export type DocumentSource = "unit" | "package" | "sample";
export type DocumentStatus = "ready" | "missing_vectors";

export type UnitDocument = {
  document_id: string;
  title: string;
  app: string;
  source: DocumentSource;
  created_at: string;
  passages: number;
  embedded: number;
  status: DocumentStatus;
  file_id: string | null;
  source_url: string;
  uploaded_by: string | null;
};

export type UnitDocuments = {
  documents: UnitDocument[];
  missing_vectors: number;
  indexing: boolean;
  index_error: string | null;
  external_model: { host: string | null; model: string } | null;
  max_bytes: number;
};

export const DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
export const MAX_TITLE = 200;

export const SOURCE_LABEL: Record<DocumentSource, string> = {
  unit: "Đơn vị tải lên",
  package: "Cài sẵn theo gói",
  sample: "Văn bản mẫu",
};

export const STATUS_LABEL: Record<DocumentStatus, string> = {
  ready: "Sẵn sàng",
  missing_vectors: "Chưa tính véc-tơ",
};

const BASE = "/v1/assistant/documents";

export const fetchDocuments = (token: string | undefined) =>
  callApi<UnitDocuments>(`${BASE}/list`, token, { method: "POST" });

export const deleteDocument = (token: string | undefined, documentId: string) =>
  callApi<void>(`${BASE}/delete`, token, { method: "POST", body: JSON.stringify({ document_id: documentId }) });

export const reindexDocuments = (token: string | undefined) =>
  callApi<{ pending: number }>(`${BASE}/reindex`, token, { method: "POST" });

/** Thân là nội dung tệp nguyên văn như POST /v1/files, nên không đi qua callApi vốn đặt Content-Type JSON. */
export async function uploadDocument(token: string | undefined, file: File, title: string): Promise<UnitDocument> {
  const query = new URLSearchParams({ title: title.trim(), name: file.name });
  let response: Response;
  try {
    response = await fetch(`${BASE}?${query}`, {
      method: "POST",
      body: file,
      headers: { Authorization: `Bearer ${token ?? ""}`, "Content-Type": DOCX_TYPE },
    });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ; kiểm tra mạng rồi thử lại");
  }
  const body: unknown = await response.json().catch(() => undefined);
  if (!response.ok) {
    const reason =
      typeof body === "object" && body !== null && "error" in body && typeof body.error === "string"
        ? body.error
        : undefined;
    throw new ApiError(response.status, reason ?? `Máy chủ trả lỗi ${response.status}`, reason !== undefined);
  }
  return body as UnitDocument;
}

/** Lý do không gửi được tệp, hay null khi gửi được. Chỉ xét đuôi và cỡ; nội dung do dịch vụ kiểm. */
export function fileProblem(file: File | null, maxBytes: number): string | null {
  if (!file) return "Chọn tệp Word (.docx).";
  if (!file.name.toLowerCase().endsWith(".docx")) {
    return "Chỉ nhận tệp Word .docx. Tệp .doc cũ hay PDF thì mở bằng Word, lưu thành .docx rồi tải lên.";
  }
  if (file.size === 0) return "Tệp rỗng.";
  if (file.size > maxBytes) return `Tệp lớn quá giới hạn ${megabytes(maxBytes)}.`;
  return null;
}

export function titleProblem(title: string): string | null {
  const clean = title.trim();
  if (!clean) return "Nhập tên văn bản.";
  if (clean.length > MAX_TITLE) return `Tên văn bản tối đa ${MAX_TITLE} ký tự.`;
  return null;
}

/** Tên văn bản gợi ý từ tên tệp: bỏ đuôi, đổi gạch thành khoảng trắng. */
export const titleFromFile = (name: string) =>
  name
    .replace(/\.docx$/i, "")
    .replace(/[-_]+/g, " ")
    .trim();

export const megabytes = (bytes: number) => `${Math.round(bytes / (1024 * 1024))} MB`;

/** Địa chỉ nguồn mở được trên trình duyệt của văn bản cài theo gói; địa chỉ nội bộ hay trống thì null. */
export const publicSource = (document: UnitDocument) =>
  /^https?:\/\//i.test(document.source_url) ? document.source_url : null;

/** Tên tệp khi tải bản gốc về: tên văn bản bỏ ký tự hệ điều hành không cho đặt trong tên tệp. */
export const downloadName = (title: string) =>
  `${
    title
      .replace(/[\\/:*?"<>|]+/g, " ")
      .replace(/\s+/g, " ")
      .trim() || "van-ban"
  }.docx`;
