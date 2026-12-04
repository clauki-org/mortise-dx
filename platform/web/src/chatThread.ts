// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các lượt hỏi, đáp của một cuộc hội thoại trên màn hình trợ lý (#409): mỗi lượt giữ câu đã hỏi, rồi câu trả lời hay
// lỗi khi dịch vụ trả về. Trí nhớ hội thoại ở dịch vụ (ADR 0101) không giữ câu trả lời; chatStore.ts giữ các lượt đã
// có câu trả lời trong bộ nhớ phiên của trình duyệt để mở lại được. ChatThread.tsx vẽ các lượt; phần thuần ở đây để
// test không cần trình duyệt.

import { useRef, useState } from "react";

export type Turn<Asked, Answer> = {
  id: number;
  question: string;
  asked: Asked;
  answer?: Answer;
  error?: unknown;
};

export const nextId = (turns: Turn<unknown, unknown>[]) => turns.reduce((max, turn) => Math.max(max, turn.id + 1), 0);

export const waiting = (turn: Turn<unknown, unknown>) => !("answer" in turn) && !("error" in turn);

export function added<Asked extends { question: string }, Answer>(
  turns: Turn<Asked, Answer>[],
  id: number,
  asked: Asked,
): Turn<Asked, Answer>[] {
  return [...turns, { id, question: asked.question, asked }];
}

export function settled<Asked, Answer>(
  turns: Turn<Asked, Answer>[],
  id: number,
  result: { answer: Answer } | { error: unknown },
): Turn<Asked, Answer>[] {
  return turns.map((turn) => (turn.id === id ? { ...turn, ...result } : turn));
}

/**
 * Hỏi từng câu một: đang chờ một câu thì câu sau bị bỏ, để thứ tự lượt trên màn hình đúng thứ tự dịch vụ nhớ câu hỏi.
 * `reset` thay mọi lượt bằng `turns` (mặc định rỗng: cuộc mới; có lượt: mở lại cuộc cũ); câu trả lời về muộn của cuộc
 * cũ không chen vào cuộc mới. `initial` là các lượt lúc màn hình mở.
 */
export function useThread<Asked extends { question: string }, Answer>(
  ask: (asked: Asked) => Promise<Answer>,
  initial: () => Turn<Asked, Answer>[] = () => [],
) {
  const [turns, setTurns] = useState<Turn<Asked, Answer>[]>(initial);
  // Mã lượt mới phải lớn hơn mọi mã đã có: lượt mở lại mang mã cũ, trùng mã thì câu trả lời về sai lượt.
  const next = useRef(nextId(turns));
  const generation = useRef(0);
  // Hai lần bấm sát nhau xảy ra trước khi trang vẽ lại, nên cờ đang hỏi giữ ở ref, không đọc từ `turns`.
  const pending = useRef(false);
  const send = (asked: Asked) => {
    const question = asked.question.trim();
    if (!question || pending.current) return;
    pending.current = true;
    const id = next.current++;
    const current = generation.current;
    const trimmed = { ...asked, question };
    setTurns((all) => added(all, id, trimmed));
    ask(trimmed)
      .then(
        (answer): { answer: Answer } | { error: unknown } => ({ answer }),
        (error: unknown) => ({ error }),
      )
      .then((result) => {
        if (current !== generation.current) return;
        pending.current = false;
        setTurns((all) => settled(all, id, result));
      });
  };
  const reset = (restored: Turn<Asked, Answer>[] = []) => {
    generation.current++;
    pending.current = false;
    next.current = nextId(restored);
    setTurns(restored);
  };
  return { turns, busy: turns.some(waiting), send, reset };
}
