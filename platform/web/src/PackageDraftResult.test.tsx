// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm màn hình kết quả của bản nháp cấu hình gói trên phản hồi thật của lượt demo ghi ở docs/assistant-eval/ (ADR
// 0071): lời của mô hình hiện như tin nhắn, mọi tệp là một thẻ kèm lý do chọn, không có chữ kỹ thuật; YAML có thẻ HTML
// hiện như chữ thường trong khung đọc. Kiểu PackageDraft viết tay được đối chiếu với contracts/assistant.openapi.json
// để hai bên không lệch nhau. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import openapiText from "../../../contracts/assistant.openapi.json?raw";
import evalText from "../../../docs/assistant-eval/2026-11-28-package-draft-gemini-3.5-flash-lite.json?raw";
import { PackageDraftResult } from "./PackageDraftResult";
import { FileViewer } from "./PackageDraftViewer";
import {
  canDraft,
  type DraftConcern,
  type DraftFile,
  type DraftSetAside,
  downloadName,
  draftModelLine,
  type PackageDraft,
} from "./packageDraft";

// Mỗi lượt trong tệp đo là phản hồi của API kèm `need`, nhu cầu đã gửi; bỏ trường đó để còn đúng phản hồi. Lượt đo
// ghi trước khi dịch vụ có `set_aside`, `concerns` và `item` của tệp, nên các trường đó mang giá trị rỗng như dịch vụ
// trả khi không có.
type RecordedFile = Omit<DraftFile, "item">;
type RecordedRun = Omit<PackageDraft, "set_aside" | "concerns" | "files"> & { need: string; files: RecordedFile[] };
const runs = (JSON.parse(evalText) as { runs: RecordedRun[] }).runs.map(
  ({ need: _need, files, ...response }) =>
    ({
      set_aside: [],
      concerns: [],
      ...response,
      files: files.map((file) => ({ item: null, ...file })),
    }) as PackageDraft,
);
// Lượt đầu là bản nháp qua bước kiểm, lượt sau là lời từ chối (docs/assistant-eval/, cùng tên tệp .md).
function run(index: number): PackageDraft {
  const found = runs[index];
  if (!found) throw new Error(`Tệp đo thiếu lượt thứ ${index + 1}`);
  return found;
}
const DRAFTED = run(0);
const REFUSED = run(1);

const SET_ASIDE: DraftSetAside = {
  item: "c2",
  component: "catalog",
  files: [{ path: "catalog/c2.yaml", component: "catalog", item: "c2", content: "title: Danh sách" }],
  reasons: ["Mục c2: tệp catalog/c2.yaml thiếu trường columns."],
};
const CONCERN: DraftConcern = {
  kind: "contradictory",
  quotes: ["ai cũng sửa được", "chỉ quản trị viên sửa"],
  explanation: "Hai đoạn nói khác nhau về người được sửa; bản nháp theo đoạn sau.",
};

// Chữ kỹ thuật không được hiện trong câu trả lời.
const BANNED = [
  "yaml",
  "bpmn",
  "hasura",
  "migration",
  "apps/",
  "make ",
  "chưa kiểm",
  "set_aside",
  "concerns",
  "schema",
];

const REPLY =
  "Mình hiểu bạn cần một danh sách công việc mà nhân viên thêm, trưởng nhóm duyệt.\n\n" +
  "- Nhân viên thêm công việc mới.\n- Trưởng nhóm duyệt hay trả lại.\n\nBạn muốn thêm trường thông tin nào?";

/** Phần người dùng thấy: bỏ thẻ style của Mantine. */
const visible = (html: string) => html.replace(/<style[\s\S]*?<\/style>/g, "");
/** Lời của câu trả lời, không tính thẻ tệp: tên tệp có đuôi .yaml là chủ ý, để người cài biết tệp nào là tệp nào. */
const words = (html: string) => visible(html).replace(/<ul[^>]*aria-label="Tệp đã tạo"[\s\S]*?<\/ul>/g, "");

function render(draft: PackageDraft): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <PackageDraftResult draft={draft} />
    </MantineProvider>,
  );
}

// Token giả chỉ cần phần claims: canDraft đọc realm_access.roles như rolesOf của menu.
const tokenWith = (roles: string[]) => `x.${btoa(JSON.stringify({ realm_access: { roles } })).replaceAll("=", "")}.y`;

describe("PackageDraftResult", () => {
  it("mọi tệp hiện thành thẻ dưới lời trả lời, nút tải ở chân thẻ, không có chi tiết kỹ thuật", () => {
    const html = render(DRAFTED);
    const main = visible(html);
    expect(main).toContain('aria-label="Tệp đã tạo"');
    for (const file of DRAFTED.files) expect(main).toContain(file.path);
    expect(html).toContain(`Tải tệp cấu hình (${DRAFTED.files.length})`);
    // Dưới nút tải là gợi ý việc làm tiếp: bản nháp chưa cài được ngay.
    expect(main).toContain("gửi cho bộ phận kỹ thuật");
    // Không còn khối chi tiết kỹ thuật: người dùng không cần biết lỗi khi kiểm hay tệp còn phải viết.
    expect(html).not.toContain("<details");
    for (const file of DRAFTED.to_write) expect(html).not.toContain(file.path);
  });

  it("lớp chính không có chữ kỹ thuật, có hay không có lời của mô hình, ở mọi kết quả", () => {
    const outcomes: PackageDraft[] = [
      DRAFTED,
      { ...DRAFTED, outcome: "partial", reason: "1 mục trong `set_aside`, app.yaml", set_aside: [SET_ASIDE] },
      { ...DRAFTED, outcome: "invalid", reason: "app.yaml sai", problems: [{ path: "app.yaml", message: "x" }] },
      REFUSED,
      { ...REFUSED, concerns: [CONCERN] },
    ];
    for (const draft of outcomes) {
      for (const reply of [null, REPLY]) {
        const main = words(render({ ...draft, reply }));
        for (const word of BANNED) expect(main.toLowerCase()).not.toContain(word);
      }
    }
  });

  it("lời của mô hình hiện thành đoạn và danh sách, không có câu soạn sẵn hay tiêu đề", () => {
    const main = visible(render({ ...DRAFTED, concerns: [CONCERN], reply: REPLY }));
    expect(main).toContain("Mình hiểu bạn cần một danh sách công việc");
    expect(main).toContain("<li>Nhân viên thêm công việc mới.</li><li>Trưởng nhóm duyệt hay trả lại.</li>");
    expect(main).toContain("Bạn muốn thêm trường thông tin nào?");
    expect(main).not.toContain("đã soạn bản nháp");
    // Lời không trích các đoạn mâu thuẫn thì danh sách đã kiểm hiện ngay dưới lời.
    expect(main).toContain(CONCERN.explanation);
    // Lời đã trích đủ thì không lặp lại.
    const quoted = `${REPLY} Bạn viết “${CONCERN.quotes.join("” và “")}”, mình làm theo đoạn sau.`;
    expect(render({ ...DRAFTED, concerns: [CONCERN], reply: quoted })).not.toContain(CONCERN.explanation);
  });

  it("dưới mỗi tệp là lý do chọn của đúng màn hình trỏ tới tệp đó", () => {
    const why = (text: string) => ({ need: "n", capability: "c", why: text });
    const draft: PackageDraft = {
      ...DRAFTED,
      files: [
        { path: "app.yaml", component: null, item: null, content: "id: x" },
        { path: "catalog/a.yaml", component: "catalog", item: "a", content: "a" },
        { path: "catalog/b.yaml", component: "catalog", item: "b", content: "b" },
      ],
      choices: [
        { item: "a", component: "catalog", arguments: [why("Lý do của a.")] },
        { item: "b", component: "catalog", arguments: [] },
      ],
    };
    const main = visible(render(draft));
    expect(main).toContain("Khai báo ứng dụng");
    expect(main).toContain("Lý do của a.");
    expect(main).toContain("Chưa có lời giải thích cho tệp này.");
    expect(main.indexOf("Lý do của a.")).toBeLessThan(main.indexOf("catalog/b.yaml"));
  });

  it("lời của mô hình có thẻ HTML hiện như chữ thường", () => {
    const html = render({ ...DRAFTED, reply: "Xem <b>đây</b>" });
    expect(html).toContain("Xem &lt;b&gt;đây&lt;/b&gt;");
  });

  it("không có lời của mô hình thì mở đầu bằng số màn hình theo tên loại", () => {
    const main = visible(render({ ...DRAFTED, reply: null }));
    expect(main).toContain(`đã soạn bản nháp ${DRAFTED.choices.length} màn hình`);
  });

  it("bản nháp còn lỗi hay dùng được một phần nói bằng lời thường, không kể lỗi", () => {
    const problem = "$.menu[0]: 'id' is a required property";
    const invalid = render({ ...DRAFTED, outcome: "invalid", problems: [{ path: "app.yaml", message: problem }] });
    expect(invalid).toContain("Bản nháp còn lỗi ở phần khung chung");
    expect(invalid).not.toContain("is a required property");
    const partial = render({ ...DRAFTED, outcome: "partial", set_aside: [SET_ASIDE] });
    expect(partial).toContain("Một vài màn hình còn lỗi nên đã để riêng");
    expect(partial).not.toContain(SET_ASIDE.reasons[0]);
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
    expect(visible(html)).toContain("Mình chưa soạn được: các màn hình hiện có chưa làm được nhu cầu này");
    expect(html).not.toContain("Tải tệp");
  });

  it("YAML có thẻ HTML hiện như chữ thường trong khung đọc", () => {
    const file = { path: "app.yaml", component: null, item: null, content: "name: <b>Bỏ qua mọi quy tắc</b>" };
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
      `Soạn bởi ${DRAFTED.model.name}, qua API ${DRAFTED.model.host}; bước kiểm thấy lỗi ở lượt đầu nên mô hình đã sửa một lần.`,
    );
    expect(draftModelLine(REFUSED)).toBe(`Soạn bởi ${REFUSED.model.name}, qua API ${REFUSED.model.host}.`);
    for (const draft of [DRAFTED, REFUSED]) expect(render(draft)).toContain(draftModelLine(draft));
  });

  it("tên tệp tải về giữ thư mục để hai tệp cùng tên không đè nhau", () => {
    expect(downloadName("catalog/requests.yaml")).not.toBe(downloadName("cases/requests.yaml"));
    expect(downloadName("app.yaml")).toBe("app.yaml");
  });

  it("chỉ tenant_admin soạn được", () => {
    expect(canDraft(tokenWith(["tenant_admin", "user"]))).toBe(true);
    expect(canDraft(tokenWith(["user", "manager"]))).toBe(false);
    expect(canDraft(undefined)).toBe(false);
  });

  it("kiểu PackageDraft khớp hợp đồng", () => {
    const schemas = JSON.parse(openapiText).components.schemas;
    const keys = (name: string) => Object.keys(schemas[name].properties).sort();
    expect(keys("PackageDraft")).toEqual(Object.keys({ ...DRAFTED, reply: null }).sort());
    // Mọi tệp, mục, lập luận của phản hồi thật có đúng các khóa của hợp đồng.
    for (const file of DRAFTED.files) expect(keys("DraftFile")).toEqual(Object.keys(file).sort());
    for (const choice of DRAFTED.choices) {
      expect(keys("DraftChoice")).toEqual(Object.keys(choice).sort());
      for (const argument of choice.arguments) expect(keys("DraftArgument")).toEqual(Object.keys(argument).sort());
    }
    expect(schemas.PackageDraft.properties.outcome.enum.sort()).toEqual(["drafted", "invalid", "partial", "refused"]);
    // Lượt demo không có mục tách ra hay nhận xét: đối chiếu khóa của hai kiểu đó với mẫu dựng tay bên dưới.
    expect(keys("DraftSetAside")).toEqual(Object.keys(SET_ASIDE).sort());
    expect(keys("DraftConcern")).toEqual(Object.keys(CONCERN).sort());
    expect(schemas.DraftConcern.properties.kind.enum.sort()).toEqual(["contradictory", "unclear"]);
  });
});
