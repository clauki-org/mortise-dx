// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Danh sách "Xem lịch sử" gộp cuộc dịch vụ nhớ với cuộc thẻ trình duyệt giữ (AssistantHistory.tsx): cuộc chỉ bấm câu
// mẫu (dịch vụ không nhớ) vẫn có trên danh sách, cùng một cuộc không hiện hai lần, mới nhất trước.

import { describe, expect, it } from "vitest";
import { entries } from "./AssistantHistory";
import type { Conversation } from "./assistantMemory";

const remembered = (id: string, questions: string[], at: string): Conversation => ({
  conversation_id: id,
  kind: "data",
  app: "kho",
  turns: questions.map((question) => ({ question, resolved: null, asked_at: at })),
});

describe("lịch sử hội thoại", () => {
  it("gộp hai nguồn theo mã cuộc, lấy bên có nhiều câu hơn, mới nhất trước", () => {
    const list = entries(
      [remembered("c1", ["Câu gõ"], "2026-12-04T03:00:00Z"), remembered("c2", ["Cũ"], "2026-12-03T03:00:00Z")],
      [
        { id: "c1", at: Date.parse("2026-12-04T03:05:00Z"), turns: [{ question: "Câu gõ" }, { question: "Câu mẫu" }] },
        { id: "c3", at: Date.parse("2026-12-04T04:00:00Z"), turns: [{ question: "Chỉ câu mẫu" }] },
      ],
    );
    expect(list.map((entry) => entry.id)).toEqual(["c3", "c1", "c2"]);
    expect(list[1]?.questions.map((turn) => turn.question)).toEqual(["Câu gõ", "Câu mẫu"]);
  });

  it("bỏ cuộc dịch vụ trả về mà không có câu nào", () => {
    expect(entries([remembered("c1", [], "2026-12-04T03:00:00Z")], [])).toEqual([]);
  });
});
