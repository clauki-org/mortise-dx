// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình chung của ba cách hỏi của thành phần trợ lý (hỏi văn bản: Assistant.tsx, hỏi dữ liệu: AssistantData.tsx,
// hỏi chung: AssistantRouted.tsx): khung chat của ChatLayout.tsx với lời chào và câu mẫu khi chưa hỏi gì, luồng hội
// thoại (ChatThread.tsx), ô hỏi dính đáy và lịch sử bên phải (AssistantHistory.tsx) khi màn hình có trí nhớ hội thoại.
// Mỗi màn hình chỉ đưa cách hỏi, câu mẫu và cách vẽ câu trả lời; không có chữ của lĩnh vực nào.

import { Button } from "@mantine/core";
import { IconPlus } from "@tabler/icons-react";
import type { ReactNode } from "react";
import type { useAssistantHistory } from "./AssistantHistory";
import { ChatLayout, ChatWelcome, SuggestionChip } from "./ChatLayout";
import { ChatComposer, ChatThread } from "./ChatThread";
import type { Turn } from "./chatThread";

export type Example = { key: string; question: string; onAsk: () => void };

type Props<Asked, Answer> = {
  title: string;
  /** Lời giới thiệu của mục (cấu hình của gói), hiện dưới lời chào. */
  intro: string;
  /** Câu luôn hiện dưới ô hỏi, ví dụ phạm vi dữ liệu của câu trả lời. */
  note?: string;
  thread: { turns: Turn<Asked, Answer>[]; busy: boolean; reset: () => void };
  onSend: (question: string) => void;
  examples: Example[];
  pending: string;
  /** Tiêu đề của thông báo khi một lượt lỗi. */
  errorTitle?: string;
  /** Không có thì màn hình không có lịch sử, chỉ có nút cuộc mới. */
  history?: ReturnType<typeof useAssistantHistory>;
  children: (answer: Answer, turn: Turn<Asked, Answer>) => ReactNode;
};

const KEYS = "Enter để gửi, Shift+Enter để xuống dòng.";

export function AssistantChat<Asked, Answer>(props: Props<Asked, Answer>) {
  const {
    title,
    intro,
    note,
    thread,
    onSend,
    examples,
    pending,
    errorTitle = "Chưa hỏi được",
    history,
    children,
  } = props;
  const empty = thread.turns.length === 0;
  const actions = history?.actions ?? (
    <Button
      variant="default"
      size="compact-sm"
      leftSection={<IconPlus size={14} aria-hidden />}
      onClick={() => thread.reset()}
    >
      Cuộc hội thoại mới
    </Button>
  );
  return (
    <ChatLayout
      title={title}
      actions={actions}
      label="Hội thoại"
      history={history?.panel}
      composer={<ChatComposer busy={thread.busy} onSend={onSend} hint={note ? `${note} ${KEYS}` : KEYS} />}
    >
      {history?.notice}
      {empty && !history?.notice && (
        <ChatWelcome title="Bạn muốn hỏi gì?" description={intro}>
          {examples.map((example) => (
            <SuggestionChip key={example.key} disabled={thread.busy} onClick={example.onAsk}>
              {example.question}
            </SuggestionChip>
          ))}
        </ChatWelcome>
      )}
      {/* Mô hình chạy trên CPU có thể mất hàng chục giây. */}
      <ChatThread turns={thread.turns} pending={pending} errorTitle={errorTitle}>
        {children}
      </ChatThread>
    </ChatLayout>
  );
}
