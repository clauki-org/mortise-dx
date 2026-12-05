// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm khung hội thoại của trợ lý (#409): lượt mới thêm vào cuối, câu trả lời về đúng lượt của nó, và cách vẽ: câu hỏi,
// dòng chờ (`role="status"`), lỗi, câu trả lời theo thứ tự hỏi trong một `role="log"`, câu trả lời có nhãn "Trợ lý"; ô
// hỏi có tên và lời gợi ý; lời chào và câu mẫu chỉ khi hội thoại trống. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AssistantChat } from "./AssistantChat";
import { ChatBarExtra, ChatLayout } from "./ChatLayout";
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
    // Mỗi câu trả lời và dòng chờ nằm dưới nhãn "Trợ lý"; dòng chờ là một status.
    expect(page.split(">Trợ lý</p>")).toHaveLength(3);
    expect(page).toContain('role="status"');
  });

  it("lượt lỗi hiện thông báo lỗi, không hiện câu trả lời", () => {
    const turns = settled(added<Asked, string>([], 0, { question: "Câu lỗi" }), 0, { error: new Error("mất mạng") });
    const page = html(turns);
    expect(page).toContain("Chưa hỏi được");
    expect(page).not.toContain("Đang trả lời.");
  });
});

function screen(turns: Turn<Asked, string>[]) {
  return renderToStaticMarkup(
    <MantineProvider>
      <AssistantChat
        title="Trợ lý"
        intro="Hỏi về văn bản của đơn vị."
        note="Số liệu chỉ gồm dữ liệu được quyền xem."
        thread={{ turns, busy: false, reset: () => undefined }}
        onSend={() => undefined}
        examples={[{ key: "a", question: "Câu mẫu một", onAsk: () => undefined }]}
        pending="Đang trả lời."
      >
        {(answer) => <p>{answer}</p>}
      </AssistantChat>
    </MantineProvider>,
  );
}

describe("màn hình trợ lý", () => {
  it("lời chào và câu mẫu chỉ hiện khi hội thoại còn trống, câu mẫu là nút mang đúng câu", () => {
    const empty = screen([]);
    expect(empty).toContain("Hỏi về văn bản của đơn vị.");
    expect(empty).toMatch(/<button[^>]*>Câu mẫu một<\/button>/);
    const asked = screen(settled(added<Asked, string>([], 0, { question: "Câu gõ" }), 0, { answer: "Đáp" }));
    expect(asked).not.toContain("Câu mẫu một");
    expect(asked).toContain('aria-label="Hội thoại"');
    expect(asked).toContain('role="log"');
  });

  it('ô hỏi có tên "Câu hỏi", nút "Hỏi" không bị khóa khi ô trống, lời gợi ý nối vào ô và luôn có câu phạm vi', () => {
    const html = screen([]);
    expect(html).toContain('aria-label="Câu hỏi"');
    const described = html.match(/<textarea[^>]*aria-describedby="([^"]+)"/)?.[1];
    expect(described && html).toContain(`id="${described}"`);
    expect(html).toContain("Số liệu chỉ gồm dữ liệu được quyền xem. Enter để gửi");
    expect(html).toMatch(/<button[^>]*aria-label="Hỏi"(?![^>]*disabled)[^>]*>/);
  });

  it("ô hỏi đứng riêng cũng có tên và nút gửi", () => {
    const html = renderToStaticMarkup(
      <MantineProvider>
        <ChatComposer busy onSend={() => undefined} />
      </MantineProvider>,
    );
    expect(html).toContain('aria-label="Câu hỏi"');
    // Đang chờ câu trả lời thì nút gửi bị khóa.
    expect(html).toMatch(/<button[^>]*aria-label="Hỏi"[^>]*disabled/);
  });
});

describe("thanh trên của khung chat", () => {
  // Nút "Chỉnh sửa" của quản trị org (EditMode.tsx) nằm trên thanh của khung, trước vùng hội thoại, không đứng riêng.
  const layout = (extra: React.ReactNode) =>
    renderToStaticMarkup(
      <MantineProvider>
        <ChatBarExtra.Provider value={extra}>
          <ChatLayout
            title="Trợ lý"
            label="Hội thoại"
            actions={<button type="button">Cuộc mới</button>}
            composer={null}
          >
            <p>Lời chào</p>
          </ChatLayout>
        </ChatBarExtra.Provider>
      </MantineProvider>,
    );

  it("nút của trang đứng sau nút của màn hình, trên cùng thanh với tiêu đề", () => {
    const out = layout(<button type="button">Chỉnh sửa</button>);
    const bar = out.slice(0, out.indexOf('aria-label="Hội thoại"'));
    expect(bar).toContain("Trợ lý");
    expect(bar.indexOf("Cuộc mới")).toBeLessThan(bar.indexOf("Chỉnh sửa"));
  });

  it("không có nút của trang thì thanh chỉ có nút của màn hình", () => {
    expect(layout(null)).not.toContain("Chỉnh sửa");
  });
});
