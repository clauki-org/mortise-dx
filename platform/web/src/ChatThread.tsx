// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Luồng hội thoại của màn hình trợ lý hỏi đáp (#409): các lượt hỏi, đáp nối tiếp (chatThread.ts) trong cột của
// ChatLayout.tsx. Câu hỏi là bong bóng bên phải, câu trả lời là chữ bên trái cạnh biểu tượng của trợ lý; bảng số liệu,
// câu trích và mục "Chi tiết" của từng màn hình nằm trong câu trả lời. Danh sách là `role="log"`: trình đọc màn hình
// đọc lượt mới mà không đọc lại cả cuộc. ChatComposer là ô hỏi của các màn hình đó.

import { type ReactNode, useEffect, useRef, useState } from "react";
import { AssistantMessage, ChatInput, Typing, UserBubble } from "./ChatLayout";
import { type Turn, waiting } from "./chatThread";
import { ErrorNotice } from "./States";

type ThreadProps<Asked, Answer> = {
  turns: Turn<Asked, Answer>[];
  /** Câu hiện trong lúc chờ: mô hình có thể mất hàng chục giây, nói rõ để người hỏi không bấm lại. */
  pending: string;
  errorTitle: string;
  children: (answer: Answer, turn: Turn<Asked, Answer>) => ReactNode;
};

export function ChatThread<Asked, Answer>({ turns, pending, errorTitle, children }: ThreadProps<Asked, Answer>) {
  const last = useRef<HTMLElement>(null);
  const latest = turns.at(-1);
  const settledLast = latest ? !waiting(latest) : false;
  // Lượt mới và câu trả lời vừa về đều ở cuối cột, có khi dưới mép khung; cuộn tới lượt cuối. `nearest` để câu trả
  // lời dài không đẩy câu vừa hỏi lên khuất.
  useEffect(() => {
    if (turns.length > 0 || settledLast) last.current?.scrollIntoView?.({ block: "nearest" });
  }, [turns.length, settledLast]);
  if (turns.length === 0) return null;
  return (
    <div role="log" aria-label="Cuộc hội thoại">
      {turns.map((turn, index) => (
        <article
          key={turn.id}
          aria-label={`Lượt hỏi ${index + 1}`}
          ref={index === turns.length - 1 ? last : undefined}
          style={{ marginTop: index === 0 ? 0 : 28 }}
        >
          <UserBubble>{turn.question}</UserBubble>
          <AssistantMessage name="Trợ lý">
            {waiting(turn) ? (
              <Typing>{pending}</Typing>
            ) : "error" in turn ? (
              <ErrorNotice title={errorTitle} error={turn.error} />
            ) : (
              children(turn.answer as Answer, turn)
            )}
          </AssistantMessage>
        </article>
      ))}
    </div>
  );
}

type ComposerProps = {
  busy: boolean;
  onSend: (question: string) => void;
  /** Dòng nhạt dưới ô hỏi. */
  hint?: ReactNode;
};

/** Ô hỏi của màn hình trợ lý: gửi xong ô trống để gõ câu tiếp; ô trống thì bấm không gửi gì. */
export function ChatComposer({ busy, onSend, hint = "Enter để gửi, Shift+Enter để xuống dòng." }: ComposerProps) {
  const [question, setQuestion] = useState("");
  const submit = () => {
    if (!question.trim() || busy) return;
    onSend(question);
    setQuestion("");
  };
  return (
    <ChatInput
      value={question}
      onChange={setQuestion}
      onSubmit={submit}
      label="Câu hỏi"
      placeholder="Nhập câu hỏi"
      sendLabel="Hỏi"
      busy={busy}
      hint={hint}
    />
  );
}
