// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của chữ nhận dạng (OCR) trên tệp đính kèm (ADR 0092): câu GraphQL đọc platform.file_texts theo
// mã tệp, nhãn hiện cạnh tệp, và khi nào đọc lại. Dịch vụ ocr (profile `ocr`) ghi bảng đó sau khi tệp đã qua quét mã
// độc; chưa bật dịch vụ thì bảng không có dòng nào và giao diện không hiện gì. FileTextView.tsx vẽ phần này;
// CatalogDocuments.tsx gọi nó cho từng tệp.

import type { AssistantConfig } from "./assistant";
import type { Tone } from "./tones";

export type FileText = {
  file_id: string;
  status: "working" | "done" | "skipped" | "failed";
  /** Chữ từng trang; các đoạn trong trang cách nhau bằng một dòng trống. */
  pages: string[];
  engine: string | null;
  reason: string | null;
};

export const FILE_TEXTS_QUERY =
  "query($ids: [uuid!]!) { rows: platform_file_texts(where: {file_id: {_in: $ids}}) " +
  "{ file_id status pages engine reason } }";

/** Chủ văn bản của trợ lý cho chữ nhận dạng (FILES trong platform/services/assistant/app/file_texts.py). */
export const FILES_OWNER = "files";

// Dịch vụ ocr nhận tệp mỗi vài giây; tệp vừa tải lên chưa có dòng nào. Đọc lại mỗi 5 giây, tối đa 2 phút, để nhãn hiện
// mà không phải tải lại trang. Tệp chưa có dòng chỉ được chờ khi là ảnh hay PDF tải lên trong 5 phút gần đây: chưa bật
// dịch vụ (mặc định) hay tệp văn phòng thì không bao giờ có dòng, đọc lại chỉ tốn lượt gọi.
export const POLL_MS = 5_000;
export const POLL_LIMIT = 24;
const RECENT_MS = 5 * 60_000;
// Cùng danh sách với CONTENT_TYPES của platform/services/ocr/app/engine.py.
const OCR_TYPES = new Set([
  "application/pdf",
  "image/png",
  "image/jpeg",
  "image/tiff",
  "image/bmp",
  "image/gif",
  "image/webp",
]);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Mã tệp đưa vào câu truy vấn; mã sai dạng (cột tệp trống) làm hỏng cả câu vì biến có kiểu uuid. */
export const textIds = (ids: string[]) => ids.filter((id) => UUID.test(id));

/** Nhãn cạnh tệp; null khi không có gì để báo (chưa bật dịch vụ, hay tệp không phải ảnh, PDF). */
export function textBadge(text: FileText | undefined): { label: string; tone: Tone; title?: string } | null {
  switch (text?.status) {
    case "done":
      return { label: "Đã nhận dạng chữ", tone: "ok", title: text.reason ?? undefined };
    case "working":
      return { label: "Đang nhận dạng chữ", tone: "info" };
    case "failed":
      return { label: "Chưa nhận dạng được chữ", tone: "warn", title: text.reason ?? undefined };
    default:
      return null;
  }
}

type Uploaded = { id: string; contentType: string; created?: string };

/** Còn cần đọc lại: có tệp đang nhận dạng, hay ảnh, PDF vừa tải lên mà chưa có dòng nào. */
export function shouldPoll(files: Uploaded[], texts: FileText[], now: number = Date.now()): boolean {
  const known = new Map(texts.map((text) => [text.file_id, text.status]));
  if (texts.some((text) => text.status === "working")) return true;
  return files.some(
    (file) =>
      !known.has(file.id) &&
      OCR_TYPES.has(file.contentType) &&
      file.created !== undefined &&
      now - Date.parse(file.created) < RECENT_MS,
  );
}

/** Cấu hình trợ lý hỏi riêng một tệp: tìm và trích trong chữ nhận dạng của tệp đó. */
export const askFileConfig = (fileId: string): AssistantConfig => ({
  intro: "Hỏi về nội dung tệp này. Câu trả lời trích nguyên văn từ chữ đã nhận dạng; đối chiếu với tệp gốc.",
  documents: [fileId],
});
