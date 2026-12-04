// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của màn hình soạn bản nháp gói (ADR 0071, ADR 0115): kiểu phản hồi theo PackageDraft trong
// contracts/assistant.openapi.json và lời gọi POST /v1/assistant/package-drafts. Bản nháp là một tệp model.yaml.
// PackageDraftPage.tsx hiển thị; Shell.tsx chỉ đặt màn hình lên menu cho quản trị đơn vị.

import { callApi } from "./api";
import { type ModelInfo, modelWhere } from "./assistant";

export type DraftProblem = { path: string; message: string };
export type DraftFile = { path: string; content: string };
// Phần nhu cầu mà model.yaml không diễn đạt được; `explanation` là câu dịch vụ viết theo loại, đọc được ngay.
export type DraftGap = {
  kind: "map" | "workflow" | "device" | "report" | "other";
  quotes: string[];
  explanation: string;
};
export type DraftConcern = { kind: "unclear" | "contradictory"; quotes: string[]; explanation: string };

export type PackageDraft = {
  outcome: "drafted" | "invalid" | "refused";
  reason: string | null;
  // Mã gói khi bản nháp qua bước kiểm: tên thư mục apps/<mã>/ và giá trị APP của lệnh cài.
  package: string | null;
  files: DraftFile[];
  problems: DraftProblem[];
  concerns: DraftConcern[];
  to_write: DraftGap[];
  model: ModelInfo;
  attempts: number;
  // Lời trả lời mô hình tự viết cho người dùng; null hay thiếu thì giao diện tự nói bằng câu của mình.
  reply?: string | null;
};

/**
 * Gửi tin vừa gõ cùng các tin trước của cuộc trò chuyện (cũ trước) làm ngữ cảnh. Độ dài tối đa của tin và ngân sách
 * của các tin trước do dịch vụ đặt và kiểm; tin quá dài nhận 400 kèm lý do, giao diện không đặt số riêng.
 */
export function draftPackage(token: string | undefined, need: string, earlier: string[], signal?: AbortSignal) {
  return callApi<PackageDraft>("/v1/assistant/package-drafts", token, {
    method: "POST",
    body: JSON.stringify({ need, earlier }),
    signal,
  });
}

/** Dòng cho quản trị viên biết bản nháp do mô hình nào soạn và nhu cầu đã đi đâu. */
export function draftModelLine(draft: PackageDraft): string {
  const repaired = draft.attempts === 2 ? "; bước kiểm thấy lỗi ở lượt đầu nên mô hình đã sửa một lần" : "";
  return `Soạn bởi ${draft.model.name}, ${modelWhere(draft.model)}${repaired}.`;
}
