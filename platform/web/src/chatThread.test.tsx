// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm khung hội thoại của trợ lý (#409): lượt mới thêm vào cuối, câu trả lời về đúng lượt của nó, và cách vẽ: câu hỏi,
// dòng chờ, lỗi, câu trả lời theo thứ tự hỏi trong một `role="log"`, câu trả lời trong bong bóng có nhãn "Trợ lý"; ô hỏi
// dính đáy, câu mẫu chỉ khi hội thoại trống. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ChatComposer, ChatThread } from "./ChatThread";
import { added, nextId, settled, type Turn, waiting } from "./chatThread";

type Asked = { question: string };

describe("các lượt hỏi", () => {
  it("mã lượt mới lớn hơn mọi mã của các lượt mở lại, để câu trả lời không về nhầm lượt cũ", () => {
    expect(nextId([])).toBe(0);
    const restored = added(added([] as Turn<Asked, string>[], 3, { question: "Cũ một" }), 7, { question: "Cũ hai" });
    expect(nextId(restored)).toBe(8);
  });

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
    // Mỗi câu trả lời và dòng chờ nằm trong bong bóng có nhãn "Trợ lý".
    expect(page.split(">Trợ lý</p>")).toHaveLength(3);
  });

  it("lượt lỗi hiện thông báo lỗi, không hiện câu trả lời", () => {
    const turns = settled(added<Asked, string>([], 0, { question: "Câu lỗi" }), 0, { error: new Error("mất mạng") });
    const page = html(turns);
    expect(page).toContain("Chưa hỏi được");
    expect(page).not.toContain("Đang trả lời.");
  });
});

function composer(empty: boolean) {
  return renderToStaticMarkup(
    <MantineProvider>
      <ChatComposer busy={false} empty={empty} onSend={() => undefined}>
        <button type="button">Câu mẫu một</button>
      </ChatComposer>
    </MantineProvider>,
  );
}

describe("ChatComposer", () => {
  it("câu mẫu chỉ hiện khi hội thoại còn trống, và nằm ngoài ô hỏi dính đáy", () => {
    const empty = composer(true);
    expect(empty).toContain("Câu mẫu một");
    expect(empty.indexOf("Câu mẫu một")).toBeLessThan(empty.indexOf("<form"));
    expect(composer(false)).not.toContain("Câu mẫu một");
  });

  it('ô hỏi có tên "Câu hỏi", nút "Hỏi" không bị khóa khi ô trống, cả khối dính đáy', () => {
    const html = composer(false);
    expect(html).toContain('aria-label="Câu hỏi"');
    // Lời "Enter để gửi" là mô tả của ô hỏi cho trình đọc màn hình.
    const described = html.match(/<textarea[^>]*aria-describedby="([^"]+)"/)?.[1];
    expect(described && html).toContain(`id="${described}"`);
    expect(html).toMatch(/<form[^>]*style="[^"]*position:sticky[^"]*bottom:0/);
    expect(html).toMatch(/<button[^>]*type="submit"(?![^>]*disabled)[^>]*>/);
  });
});
