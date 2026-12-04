// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của khung chat soạn bản nháp cấu hình gói (ADR 0071) mà PackageDraftPage.tsx ghép lại: tin của người gửi,
// câu trả lời của trợ lý (bản nháp, hay lỗi viết như một câu trả lời) và ô soạn tin, dựng từ các mảnh dùng chung của
// ChatLayout.tsx. Mọi chữ của người gửi và của mô hình hiện như chữ thường.

import { Alert, Text } from "@mantine/core";
import { ApiError } from "./api";
import { useBranding } from "./branding";
import { AssistantMessage, ChatInput, Typing, UserBubble } from "./ChatLayout";
import { errorText } from "./errorText";
import type { FileViewing } from "./PackageDraftFiles";
import { PackageDraftResult } from "./PackageDraftResult";
import type { PackageDraft } from "./packageDraft";

// Hai đường tới hạn mức: cổng chặn vì gửi quá nhiều (429), và API mô hình hết hạn mức mà dịch vụ trợ lý báo bằng 503
// cùng câu có chữ "hạn mức" (platform/services/assistant/app/providers.py). 503 đó cũng dùng cho mô hình quá tải, nên
// chỉ phân biệt được bằng câu; đổi câu bên dịch vụ thì đổi cả kiểm thử ở PackageDraftChat.test.tsx.
export function hitLimit(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  return error.status === 429 || (error.status === 503 && error.message.includes("hạn mức"));
}

export type Turn = { id: number; text: string } & (
  | { state: "pending" }
  | { state: "done"; draft: PackageDraft }
  | { state: "failed"; error: unknown }
  | { state: "stopped" }
);

// onPick chỉ có ở lượt cuối: nút sửa nhanh dưới câu trả lời cũ sửa nhầm lên bản nháp đã bị thay.
type TurnProps = { turn: Turn; onPick?: (text: string) => void; viewing: FileViewing };

export function TurnView({ turn, onPick, viewing }: TurnProps) {
  const { assistantName } = useBranding();
  return (
    <div>
      <UserBubble>{turn.text}</UserBubble>
      <AssistantMessage name={assistantName}>
        <Reply turn={turn} onPick={onPick} viewing={viewing} />
      </AssistantMessage>
    </div>
  );
}

function Reply({ turn, onPick, viewing }: TurnProps) {
  const { assistantName } = useBranding();
  if (turn.state === "pending") {
    // Dịch vụ chưa báo tiến độ từng bước, nên chỉ nói đang làm gì; không giả các bước bằng đồng hồ.
    return <Typing>{assistantName} đang soạn câu trả lời…</Typing>;
  }
  if (turn.state === "stopped") return <Text>Đã dừng. Sửa mô tả rồi gửi lại khi bạn sẵn sàng.</Text>;
  if (turn.state === "done") return <PackageDraftResult draft={turn.draft} onPick={onPick} viewing={viewing} />;
  const { text } = errorText(turn.error);
  // Chạm hạn mức là việc người gửi phải chờ, không gửi lại ngay được, nên mới tách thành khung đỏ; lỗi khác là một
  // câu trả lời bình thường kèm cách làm tiếp.
  if (hitLimit(turn.error)) {
    return (
      <Alert color="red" title="Đã chạm hạn mức">
        {text}
      </Alert>
    );
  }
  return <Text>Chưa soạn được bản nháp. {text}</Text>;
}

type ComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  busy: boolean;
  followUp: boolean;
  inputId: string;
};

export function Composer({ value, onChange, onSubmit, onStop, busy, followUp, inputId }: ComposerProps) {
  const { assistantName } = useBranding();
  // Đang soạn thì nút gửi thành nút dừng, cùng chỗ và cùng cỡ.
  return (
    <ChatInput
      value={value}
      onChange={onChange}
      onSubmit={onSubmit}
      label="Bạn muốn ứng dụng làm gì?"
      placeholder={followUp ? "Bổ sung hay sửa mô tả" : `Nhắn cho ${assistantName}`}
      sendLabel="Gửi"
      busy={busy}
      onStop={onStop}
      blockEmpty
      inputId={inputId}
      hint="Enter để gửi, Shift+Enter để xuống dòng. Bản nháp chỉ để xem lại; không có gì được cài."
    />
  );
}
