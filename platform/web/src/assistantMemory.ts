// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trí nhớ hội thoại của trợ lý (ADR 0101), phần không có React: mã cuộc hội thoại do giao diện sinh, và hai lời gọi xem,
// xóa lịch sử của chính người hỏi theo contracts/assistant.openapi.json. Lịch sử chỉ có câu hỏi đã gõ và câu đầy đủ
// dịch vụ đã hỏi thay, không có câu trả lời. AssistantHistory.tsx hiển thị.

import { callApi } from "./api";

export type ConversationTurn = { question: string; resolved: string | null; asked_at: string };
export type Conversation = {
  conversation_id: string;
  kind: "documents" | "data";
  app: string;
  turns: ConversationTurn[];
};

/**
 * Mã cuộc hội thoại mới, dạng UUID bản 4. Không dùng crypto.randomUUID vì hàm đó chỉ có trên trang HTTPS hay localhost.
 */
export function conversationId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Cuộc hội thoại còn trong hạn giữ của người đang đăng nhập; mới nhất trước. */
export async function listConversations(token: string | undefined): Promise<Conversation[]> {
  const body = await callApi<{ conversations: Conversation[] }>("/v1/assistant/conversations", token, {
    method: "POST",
    body: "{}",
  });
  return body.conversations;
}

/** Xóa mọi cuộc hội thoại của người đang đăng nhập; nhật ký câu hỏi của trợ lý không đổi. */
export function forgetConversations(token: string | undefined) {
  return callApi<{ removed: number }>("/v1/assistant/conversations/forget", token, { method: "POST", body: "{}" });
}
