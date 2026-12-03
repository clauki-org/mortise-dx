// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm khung hội thoại của trợ lý (#409): lượt mới thêm vào cuối, câu trả lời về đúng lượt của nó, và cách vẽ: câu hỏi,
// dòng chờ, lỗi, câu trả lời theo thứ tự hỏi trong một `role="log"`. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ChatThread } from "./ChatThread";
import { added, settled, type Turn, waiting } from "./chatThread";

type Asked = { question: string };

describe("các lượt hỏi", () => {
  it("thêm vào cuối, chờ tới khi có câu trả lời hay lỗi của đúng lượt đó", () => {
    let turns: Turn<Asked, string>[] = [];
    turns = added(turns, 0, { question: "Câu một" });
    turns = added(turns, 1, { question: "Câu hai" });
    expect(turns.map((turn) => turn.question)).toEqual(["Câu một", "Câu hai"]);
    expect(turns.every(waiting)).toBe(true);

    turns = settled(turns, 1, { error: new Error("hỏng") });
    turns = settled(turns, 0, { answer: "Trả lời một" });
    expect(turns[0]).toMatchObject({ question: "Câu một", answer: "Trả lời một" });
    expect(turns[1]?.error).toBeInstanceOf(Error);
    expect(turns.some(waiting)).toBe(false);
  });
});

function html(turns: Turn<Asked, string>[]) {
  return renderToStaticMarkup(
    <MantineProvider>
      <ChatThread turns={turns} pending="Đang trả lời." errorTitle="Chưa hỏi được">
        {(answer) => <p>{answer}</p>}
      </ChatThread>
    </MantineProvider>,
  );
}

describe("ChatThread", () => {
  it("không vẽ gì khi chưa hỏi câu nào", () => {
    // MantineProvider luôn chèn thẻ style của nó; khung không vẽ phần tử nào khác.
    expect(html([])).not.toContain('role="log"');
  });

  it("vẽ các lượt theo thứ tự hỏi trong một log, lượt đang chờ có dòng chờ", () => {
    let turns: Turn<Asked, string>[] = [];
    turns = added(turns, 0, { question: "Xã mình vượt bao nhiêu?" });
    turns = settled(turns, 0, { answer: "Vượt 420 m²." });
    turns = added(turns, 1, { question: "Còn dôi dư thì sao?" });
    const page = html(turns);
    expect(page).toContain('role="log"');
    expect(page).toContain('aria-label="Lượt hỏi 1"');
    expect(page).toContain('aria-label="Lượt hỏi 2"');
    const order = ["Xã mình vượt bao nhiêu?", "Vượt 420 m².", "Còn dôi dư thì sao?", "Đang trả lời."];
    const positions = order.map((text) => page.indexOf(text));
    expect(positions.every((position) => position >= 0)).toBe(true);
    expect([...positions].sort((a, b) => a - b)).toEqual(positions);
  });

  it("lượt lỗi hiện thông báo lỗi, không hiện câu trả lời", () => {
    const turns = settled(added<Asked, string>([], 0, { question: "Câu lỗi" }), 0, { error: new Error("mất mạng") });
    const page = html(turns);
    expect(page).toContain("Chưa hỏi được");
    expect(page).not.toContain("Đang trả lời.");
  });
});
