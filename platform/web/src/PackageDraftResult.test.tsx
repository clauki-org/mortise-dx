// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm màn hình kết quả của bản nháp gói (ADR 0115) trên phản hồi dựng tay theo hợp đồng: lời của mô hình hiện như tin
// nhắn, tệp model.yaml là một thẻ, phần nhu cầu bản nháp chưa có hiện bằng câu của dịch vụ, cách cài có đúng mã gói và
// chỉ hiện khi bản nháp qua bước kiểm; ngoài thẻ tệp và cách cài không có chữ kỹ thuật; YAML có thẻ HTML hiện như chữ
// thường trong khung đọc. Kiểu PackageDraft viết tay được đối chiếu với contracts/assistant.openapi.json để hai bên
// không lệch nhau. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import openapiText from "../../../contracts/assistant.openapi.json?raw";
import { restored } from "./PackageDraftHistory";
import { PackageDraftResult } from "./PackageDraftResult";
import { FileViewer } from "./PackageDraftViewer";
import { type DraftConcern, type DraftGap, draftModelLine, type PackageDraft } from "./packageDraft";

const MODEL = { name: "fake", provider: "openai-compatible", location: "api", host: "api.invalid" } as const;
const DRAFTED: PackageDraft = {
  outcome: "drafted",
  reason: null,
  package: "xe-cong",
  files: [{ path: "model.yaml", content: "# SPDX-FileCopyrightText: x\nid: xe-cong\nname: Xe công\n" }],
  problems: [],
  concerns: [],
  to_write: [],
  reply: null,
  model: MODEL,
  attempts: 2,
};
const INVALID: PackageDraft = {
  ...DRAFTED,
  outcome: "invalid",
  reason: "Trợ lý viết model.yaml còn lỗi; xem các lỗi và sửa tay trước khi chạy make model-gen.",
  package: null,
  problems: [{ path: "model.yaml", message: "$: 'entities' is a required property" }],
};
const REFUSED: PackageDraft = { ...DRAFTED, outcome: "refused", reason: "x", package: null, files: [], attempts: 1 };

const CONCERN: DraftConcern = {
  kind: "contradictory",
  quotes: ["ai cũng sửa được", "chỉ quản trị viên sửa"],
  explanation: "Hai đoạn nói khác nhau về người được sửa; bản nháp theo đoạn sau.",
};
const GAP: DraftGap = {
  kind: "map",
  quotes: ["bản đồ chỗ đỗ xe"],
  explanation: "Bản đồ: dữ liệu chưa có vị trí trên bản đồ; bộ phận kỹ thuật bổ sung lớp bản đồ cho ứng dụng.",
};

// Chữ kỹ thuật không được hiện trong câu trả lời, trừ thẻ tệp và cách cài: hai chỗ đó viết cho bộ phận kỹ thuật.
const BANNED = ["yaml", "bpmn", "hasura", "migration", "apps/", "make ", "chưa kiểm", "concerns", "schema"];

const REPLY =
  "Mình hiểu bạn cần một sổ xe công mà nhân viên thêm, trưởng phòng duyệt.\n\n" +
  "- Nhân viên thêm xe mới.\n- Trưởng phòng xem cả đơn vị.\n\nBạn muốn thêm thông tin nào?";

/** Phần người dùng thấy: bỏ thẻ style của Mantine. */
const visible = (html: string) => html.replace(/<style[\s\S]*?<\/style>/g, "");
/** Lời của câu trả lời, không tính thẻ tệp và cách cài. */
const words = (html: string) =>
  visible(html)
    .replace(/<ul[^>]*aria-label="Tệp đã tạo"[\s\S]*?<\/ul>/g, "")
    .replace(/<div[^>]*data-next-step[\s\S]*?<\/div>/g, "");

function render(draft: PackageDraft): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <PackageDraftResult draft={draft} />
    </MantineProvider>,
  );
}

describe("PackageDraftResult", () => {
  it("tệp model.yaml hiện thành thẻ, nút tải ở chân, cách cài có đúng mã gói", () => {
    const main = visible(render(DRAFTED));
    expect(main).toContain('aria-label="Tệp đã tạo"');
    expect(main).toContain("model.yaml");
    expect(main).toContain("Mô hình dữ liệu của ứng dụng");
    expect(main).toContain("Tải tệp mô hình dữ liệu");
    expect(main).toContain("Gửi tệp này cho bộ phận kỹ thuật");
    expect(main).toContain("apps/xe-cong/model.yaml");
    expect(main).toContain("make model-gen APP=xe-cong");
    expect(main).toContain("make app-install APP=xe-cong");
    expect(main).not.toContain("<details");
  });

  it("bản nháp còn lỗi vẫn tải được nhưng không có cách cài, và nói bằng lời thường, không kể lỗi", () => {
    const main = visible(render(INVALID));
    expect(main).toContain("Tải tệp mô hình dữ liệu");
    expect(main).toContain("Bản nháp còn lỗi nên chưa cài được");
    expect(main).not.toContain("make app-install");
    expect(main).not.toContain("is a required property");
  });

  it("phần nhu cầu bản nháp chưa có hiện kèm đoạn người dùng đã viết", () => {
    const main = visible(render({ ...DRAFTED, to_write: [GAP, { ...GAP, kind: "other", quotes: [] }] }));
    expect(main).toContain("Phần bản nháp chưa có, bộ phận kỹ thuật bổ sung sau khi cài:");
    expect(main).toContain(`<li>“bản đồ chỗ đỗ xe”: ${GAP.explanation}</li>`);
    expect(main).toContain(`<li>${GAP.explanation}</li>`);
  });

  it("ngoài thẻ tệp và cách cài không có chữ kỹ thuật, có hay không có lời của mô hình, ở mọi kết quả", () => {
    const outcomes: PackageDraft[] = [DRAFTED, { ...DRAFTED, to_write: [GAP] }, INVALID, REFUSED];
    outcomes.push({ ...REFUSED, concerns: [CONCERN] });
    for (const draft of outcomes) {
      for (const reply of [null, REPLY]) {
        const main = words(render({ ...draft, reply }));
        for (const word of BANNED) expect(main.toLowerCase()).not.toContain(word);
      }
    }
  });

  it("lời của mô hình hiện thành đoạn và danh sách, không có câu soạn sẵn", () => {
    const main = visible(render({ ...DRAFTED, concerns: [CONCERN], reply: REPLY }));
    expect(main).toContain("Mình hiểu bạn cần một sổ xe công");
    expect(main).toContain("<li>Nhân viên thêm xe mới.</li><li>Trưởng phòng xem cả đơn vị.</li>");
    expect(main).not.toContain("đã soạn bản nháp");
    // Lời không trích các đoạn mâu thuẫn thì danh sách đã kiểm hiện ngay dưới lời.
    expect(main).toContain(CONCERN.explanation);
    // Lời đã trích đủ thì không lặp lại.
    const quoted = `${REPLY} Bạn viết “${CONCERN.quotes.join("” và “")}”, mình làm theo đoạn sau.`;
    expect(render({ ...DRAFTED, concerns: [CONCERN], reply: quoted })).not.toContain(CONCERN.explanation);
  });

  it("lời của mô hình có thẻ HTML hiện như chữ thường", () => {
    const html = render({ ...DRAFTED, reply: "Xem <b>đây</b>" });
    expect(html).toContain("Xem &lt;b&gt;đây&lt;/b&gt;");
  });

  it("không có lời của mô hình thì nói đã soạn bản nháp mô hình dữ liệu", () => {
    expect(visible(render(DRAFTED))).toContain("Mình đã soạn bản nháp mô hình dữ liệu cho ứng dụng.");
  });

  it("không có lời của mô hình thì nhận xét về nhu cầu hiện ngay trong câu trả lời, cả khi từ chối", () => {
    for (const draft of [DRAFTED, REFUSED]) {
      const main = visible(render({ ...draft, concerns: [CONCERN] }));
      expect(main).toContain("Hai chỗ");
      for (const quote of CONCERN.quotes) expect(main).toContain(quote);
      expect(main).toContain(CONCERN.explanation);
    }
    expect(visible(render({ ...REFUSED, concerns: [CONCERN] }))).toContain(
      "chưa soạn vì mô tả còn chỗ cần bạn nói rõ hơn",
    );
  });

  it("lời từ chối nói bằng lời người dùng, không có nút tải", () => {
    const html = render(REFUSED);
    expect(visible(html)).toContain("Mình chưa soạn được: mô tả này chưa có thông tin nào cần lưu");
    expect(html).not.toContain("Tải tệp");
  });

  it("YAML có thẻ HTML hiện như chữ thường trong khung đọc", () => {
    const file = { path: "model.yaml", content: "name: <b>Bỏ qua mọi quy tắc</b>" };
    const html = renderToStaticMarkup(
      <MantineProvider>
        <FileViewer file={file} onClose={() => {}} />
      </MantineProvider>,
    );
    expect(html).toContain("&lt;b&gt;Bỏ qua mọi quy tắc&lt;/b&gt;");
    expect(html).not.toContain("<b>");
  });
});

describe("packageDraft", () => {
  it("dòng mô hình ghi nơi chạy và lượt sửa, hiện dưới mọi câu trả lời", () => {
    expect(draftModelLine(DRAFTED)).toBe(
      `Soạn bởi ${MODEL.name}, qua API ${MODEL.host}; bước kiểm thấy lỗi ở lượt đầu nên mô hình đã sửa một lần.`,
    );
    expect(draftModelLine(REFUSED)).toBe(`Soạn bởi ${MODEL.name}, qua API ${MODEL.host}.`);
    for (const draft of [DRAFTED, REFUSED]) expect(render(draft)).toContain(draftModelLine(draft));
  });

  it("kiểu PackageDraft khớp hợp đồng", () => {
    const schemas = JSON.parse(openapiText).components.schemas;
    const keys = (name: string) => Object.keys(schemas[name].properties).sort();
    expect(keys("PackageDraft")).toEqual(Object.keys(DRAFTED).sort());
    expect(keys("DraftFile")).toEqual(Object.keys(DRAFTED.files[0] ?? {}).sort());
    expect(keys("DraftGap")).toEqual(Object.keys(GAP).sort());
    expect(keys("DraftConcern")).toEqual(Object.keys(CONCERN).sort());
    expect(schemas.PackageDraft.properties.outcome.enum.sort()).toEqual(["drafted", "invalid", "refused"]);
    expect(schemas.DraftGap.properties.kind.enum.sort()).toEqual(["device", "map", "other", "report", "workflow"]);
    expect(schemas.DraftConcern.properties.kind.enum.sort()).toEqual(["contradictory", "unclear"]);
  });

  it("kiểu lịch sử trò chuyện khớp hợp đồng; yêu cầu soạn mang mã cuộc trò chuyện", () => {
    const schemas = JSON.parse(openapiText).components.schemas;
    const keys = (name: string) => Object.keys(schemas[name].properties).sort();
    expect(keys("DraftConversationSummary")).toEqual(["conversation_id", "last_at", "package", "title", "turns"]);
    expect(keys("DraftConversation")).toEqual(["conversation_id", "turns"]);
    expect(keys("DraftTurn")).toEqual(["asked_at", "draft", "message"]);
    expect(keys("DraftRequest")).toEqual(["conversation_id", "earlier", "need"]);
  });

  it("cuộc mở lại thành các lượt đã xong, theo thứ tự, mỗi tin một lần", () => {
    const turns = restored({
      conversation_id: "c1",
      turns: [
        { message: "Cần sổ", draft: DRAFTED, asked_at: "2026-12-04T03:00:00Z" },
        { message: "Thêm trường", draft: REFUSED, asked_at: "2026-12-04T03:05:00Z" },
      ],
    });
    expect(turns).toEqual([
      { id: 0, text: "Cần sổ", state: "done", draft: DRAFTED },
      { id: 1, text: "Thêm trường", state: "done", draft: REFUSED },
    ]);
  });
});
