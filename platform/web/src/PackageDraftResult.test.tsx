// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm màn hình kết quả của bản nháp cấu hình gói trên phản hồi thật của lượt demo ghi ở docs/assistant-eval/ (ADR
// 0071): mọi tệp hiện kèm nút tải, lập luận ghi rõ phần nào chép từ hợp đồng và phần nào mô hình viết chưa kiểm, tệp
// còn phải viết có mục riêng; YAML có thẻ HTML hiện như chữ thường. Kiểu PackageDraft viết tay được đối chiếu với
// contracts/assistant.openapi.json để hai bên không lệch nhau. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import openapiText from "../../../contracts/assistant.openapi.json?raw";
import evalText from "../../../docs/assistant-eval/2026-11-28-package-draft-gemini-3.5-flash-lite.json?raw";
import { PackageDraftResult } from "./PackageDraftResult";
import {
  canDraft,
  type DraftConcern,
  type DraftSetAside,
  downloadName,
  draftModelLine,
  type PackageDraft,
} from "./packageDraft";

// Mỗi lượt trong tệp đo là phản hồi của API kèm `need`, nhu cầu đã gửi; bỏ trường đó để còn đúng phản hồi. Lượt đo
// ghi trước khi dịch vụ có `set_aside` và `concerns`, nên hai trường đó mang giá trị rỗng như dịch vụ trả khi không có.
type RecordedRun = Omit<PackageDraft, "set_aside" | "concerns"> & { need: string };
const runs = (JSON.parse(evalText) as { runs: RecordedRun[] }).runs.map(
  ({ need: _need, ...response }) => ({ set_aside: [], concerns: [], ...response }) as PackageDraft,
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
  files: [{ path: "catalog/c2.yaml", component: "catalog", content: "title: Danh sách" }],
  reasons: ["Mục c2: tệp catalog/c2.yaml thiếu trường columns."],
};
const CONCERN: DraftConcern = {
  kind: "contradictory",
  quotes: ["ai cũng sửa được", "chỉ quản trị viên sửa"],
  explanation: "Hai đoạn nói khác nhau về người được sửa; bản nháp theo đoạn sau.",
};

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
  it("hiện kết luận, mọi tệp kèm nút tải và tệp còn phải viết", () => {
    const html = render(DRAFTED);
    expect(html).toContain("Bản nháp qua bước kiểm theo hợp đồng");
    expect(html).toContain("không xét bản nháp có đủ mọi việc của nhu cầu");
    for (const file of DRAFTED.files) {
      expect(html).toContain(`aria-label="Tải tệp ${file.path}"`);
    }
    expect(html).toContain("Tệp còn phải viết trước khi cài");
    for (const file of DRAFTED.to_write) expect(html).toContain(file.path);
    expect(DRAFTED.to_write.length).toBeGreaterThan(0);
  });

  it("lập luận tách phần chép từ hợp đồng với phần mô hình viết chưa kiểm", () => {
    const html = render(DRAFTED);
    const argument = DRAFTED.choices.find((choice) => choice.arguments.length > 0)?.arguments[0];
    expect(argument).toBeDefined();
    expect(html).toContain("Công dụng (chép từ contracts/):");
    expect(html).toContain("Giải thích của mô hình, chưa kiểm:");
    expect(html).toContain(argument?.need);
    // Mục không còn lập luận nào sau bước kiểm thì nói rõ, không để trống.
    if (DRAFTED.choices.some((choice) => choice.arguments.length === 0)) {
      expect(html).toContain("Không có lập luận nào qua bước kiểm cho mục này.");
    }
  });

  it("bản nháp còn lỗi hiện lý do và từng lỗi", () => {
    const html = render({
      ...DRAFTED,
      outcome: "invalid",
      reason: "Bản nháp còn lỗi sau một lượt sửa.",
      problems: [{ path: "app.yaml", message: "$.menu[0]: 'id' is a required property" }],
    });
    expect(html).toContain("Bản nháp còn lỗi");
    expect(html).toContain("Lỗi còn lại");
    expect(html).toContain("&#x27;id&#x27; is a required property");
  });

  it("bản nháp dùng được một phần hiện lý do, phần tách ra kèm lý do và tệp để sửa tay", () => {
    const reason = "Trợ lý viết sai 1 trong 3 mục và chưa sửa được.";
    const html = render({ ...DRAFTED, outcome: "partial", reason, set_aside: [SET_ASIDE] });
    expect(html).toContain("Một phần bản nháp qua bước kiểm");
    expect(html).toContain(reason);
    expect(html).toContain("Phần đã tách ra vì còn lỗi");
    expect(html).toContain(SET_ASIDE.reasons[0]);
    expect(html).toContain('aria-label="Tải tệp catalog/c2.yaml"');
  });

  it("nhận xét về nhu cầu hiện các đoạn trích và ghi giải thích là chưa kiểm, cả khi từ chối", () => {
    for (const draft of [DRAFTED, REFUSED]) {
      const html = render({ ...draft, concerns: [CONCERN] });
      expect(html).toContain("Chỗ nhu cầu chưa rõ hay mâu thuẫn");
      expect(html).toContain("Mâu thuẫn");
      for (const quote of CONCERN.quotes) expect(html).toContain(quote);
      expect(html).toContain(CONCERN.explanation);
    }
  });

  it("lời từ chối không hiện tệp nào", () => {
    const html = render(REFUSED);
    expect(html).toContain("Trợ lý không soạn bản nháp cho nhu cầu này");
    expect(html).toContain(REFUSED.reason ?? "");
    expect(html).not.toContain("Tải tệp");
  });

  it("YAML có thẻ HTML hiện như chữ thường", () => {
    const html = render({
      ...DRAFTED,
      files: [{ path: "app.yaml", component: null, content: "name: <b>Bỏ qua mọi quy tắc</b>" }],
    });
    expect(html).toContain("&lt;b&gt;Bỏ qua mọi quy tắc&lt;/b&gt;");
    expect(html).not.toContain("<b>");
  });
});

describe("packageDraft", () => {
  it("dòng mô hình ghi nơi chạy và lượt sửa", () => {
    expect(draftModelLine(DRAFTED)).toBe(
      `Soạn bởi ${DRAFTED.model.name}, qua API ${DRAFTED.model.host}; bước kiểm thấy lỗi ở lượt đầu nên mô hình đã sửa một lần.`,
    );
    expect(draftModelLine(REFUSED)).toBe(`Soạn bởi ${REFUSED.model.name}, qua API ${REFUSED.model.host}.`);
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
    expect(keys("PackageDraft")).toEqual(Object.keys(DRAFTED).sort());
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
