// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần đọc tệp của "Nhập cấu hình" (configTransferCheck.ts). Bộ kiểm viết tay phải nói cùng điều với
// contracts/preset.schema.json: ở đây chạy cả hai trên ví dụ đúng, bốn ví dụ sai của contracts/ và một loạt dòng biến
// thể, rồi so kết luận từng dòng.

import { Validator } from "@cfworker/json-schema";
import { describe, expect, it } from "vitest";
import { parse } from "yaml";
import stateNotBoolean from "../../../contracts/examples/invalid/preset.app-state-not-boolean.yaml?raw";
import choicesOnText from "../../../contracts/examples/invalid/preset.choices-on-text-field.yaml?raw";
import labelNotText from "../../../contracts/examples/invalid/preset.label-not-text.yaml?raw";
import unknownKind from "../../../contracts/examples/invalid/preset.unknown-override-kind.yaml?raw";
import example from "../../../contracts/examples/preset.example.yaml?raw";
import schemaText from "../../../contracts/preset.schema.json?raw";
import { FileError, fieldProblems, overrideProblems, readConfigFile } from "./configTransferCheck";

const schema = new Validator(JSON.parse(schemaText), "2020-12", false);
const head = { name: "vi-du", title: "Org ví dụ", branding: "brand", packages: ["supplies-commune"] };
const schemaAccepts = (data: unknown) => schema.validate(data).valid;

const override = { app: "supplies-commune", item: "stores", kind: "label", target: "name", value: "Tên" };
const field = { app: "supplies-commune", source: "app_items", code: "grade", label: "Hạng", kind: "text" };

const overrideVariants: unknown[] = [
  override,
  { ...override, target: undefined },
  { ...override, value: true },
  { ...override, value: "   " },
  { ...override, value: "x".repeat(201) },
  { ...override, kind: "color" },
  { ...override, kind: "hidden", value: false },
  { ...override, kind: "hidden", value: "false" },
  { ...override, kind: "order", value: 3 },
  { ...override, kind: "order", value: 3.5 },
  { ...override, kind: "order", value: 10000 },
  { ...override, kind: "variant", value: "cards" },
  { ...override, kind: "variant", value: "Cards" },
  { ...override, kind: "threshold", value: { warn_when: { lt: 10 } } },
  { ...override, kind: "threshold", value: { warn_when: { lt: 10, gt: 1 } } },
  { ...override, kind: "threshold", value: { worst: { lt: 10 } } },
  { ...override, kind: "threshold", value: {} },
  { ...override, kind: "section", target: "code", value: "Chung" },
  { ...override, kind: "section", target: "code", value: " " },
  { ...override, kind: "width", target: "code", value: "half" },
  { ...override, kind: "width", target: "code", value: "third" },
  { ...override, kind: "required", target: "custom.supplier", value: true },
  { ...override, kind: "required", target: "custom.supplier", value: false },
  { ...override, kind: "help", target: "code", value: "Mã in trên tem" },
  { ...override, kind: "widget", target: "kind", value: "radio" },
  { ...override, kind: "widget", target: "kind", value: "slider" },
  { ...override, target: "" },
  { ...override, app: "Kho" },
  { ...override, extra: 1 },
  { app: "supplies-commune", item: "stores", kind: "label" },
  "label",
];

const fieldVariants: unknown[] = [
  field,
  { ...field, required: true },
  { ...field, required: "yes" },
  { ...field, code: "Grade" },
  { ...field, code: "a".repeat(41) },
  { ...field, label: "" },
  { ...field, kind: "list" },
  { ...field, source: "app-items" },
  { ...field, kind: "choice" },
  { ...field, kind: "choice", choices: ["A", "B"] },
  { ...field, kind: "choice", choices: [] },
  { ...field, kind: "choice", choices: ["A", "A"] },
  { ...field, kind: "choice", choices: ["A", " "] },
  { ...field, choices: ["A"] },
  { ...field, color: "red" },
];

const clean = (row: unknown) =>
  typeof row === "object" && row !== null ? JSON.parse(JSON.stringify(row)) : (row as unknown);

describe("bộ kiểm dòng nói cùng điều với contracts/preset.schema.json", () => {
  it.each(overrideVariants.map((row) => [JSON.stringify(row), clean(row)]))("phần chỉnh %s", (_, row) => {
    const data = { ...head, overrides: { "vi-du": [row] } };
    expect(overrideProblems(row).length === 0).toBe(schemaAccepts(data));
  });

  it.each(fieldVariants.map((row) => [JSON.stringify(row), clean(row)]))("trường tùy chỉnh %s", (_, row) => {
    const data = { ...head, custom_fields: { "vi-du": [row] } };
    expect(fieldProblems(row).length === 0).toBe(schemaAccepts(data));
  });

  it("ví dụ đúng của contracts/ không có dòng sai", () => {
    expect(schemaAccepts(parse(example, { version: "1.1" }))).toBe(true);
    expect(readConfigFile(example, "vi-du").problems).toEqual([]);
  });

  it.each([
    ["preset.app-state-not-boolean.yaml", stateNotBoolean],
    ["preset.choices-on-text-field.yaml", choicesOnText],
    ["preset.label-not-text.yaml", labelNotText],
    ["preset.unknown-override-kind.yaml", unknownKind],
  ])("ví dụ sai %s bị cả hai từ chối", (_, text) => {
    expect(schemaAccepts(parse(text, { version: "1.1" }))).toBe(false);
    expect(readConfigFile(text, "vi-du").problems).toHaveLength(1);
  });
});

describe("readConfigFile", () => {
  const file = `# chú thích
overrides:
  dmt:
    - { app: kho, item: stores, kind: label, value: Kho }
    - { app: kho, item: stores, kind: label, target: name, value: true }
    - { app: kho, item: stores, kind: label, value: Kho khác }
apps:
  dmt:
    field-ops: yes
name: mau
`;

  it("tệp của tenant khác áp cho tenant đang đăng nhập; báo dòng sai, số dòng và dòng trùng", () => {
    const read = readConfigFile(file, "tinh-mau");
    expect(read.tenant).toBe("dmt");
    expect(read.ignored).toEqual(["name"]);
    expect(read.problems).toEqual([
      expect.objectContaining({ where: "overrides.dmt[1]", line: 5, reason: "value không đúng dạng của loại label" }),
      expect.objectContaining({
        where: "overrides.dmt[2]",
        line: 6,
        reason: expect.stringMatching(/^trùng phần chỉnh/),
      }),
    ]);
    // YAML 1.1 như PyYAML của bộ cài: yes là true.
    expect(read.apps).toEqual([{ where: "apps.dmt.field-ops", line: 9, row: { app: "field-ops", enabled: true } }]);
    expect(read.overrides[0]?.row.target).toBe("");
  });

  it("ưu tiên phần của tenant đang đăng nhập khi tệp có nhiều org", () => {
    const many = "apps:\n  dmt: { a: true }\n  tinh-mau: { b: false }\n";
    expect(readConfigFile(many, "tinh-mau").apps.map((entry) => entry.row.app)).toEqual(["b"]);
    expect(() => readConfigFile(many, "khac")).toThrow(/nhiều org \(dmt, tinh-mau\)/);
  });

  it("báo lỗi của cả tệp: sai cú pháp, không có cấu hình, khóa không xếp theo tenant", () => {
    expect(() => readConfigFile("overrides: [", "t")).toThrow(FileError);
    expect(() => readConfigFile("- a\n", "t")).toThrow(/phải là các khóa/);
    expect(() => readConfigFile("apps: [a]\n", "t")).toThrow(/xếp theo mã tenant gốc/);
    expect(() => readConfigFile("apps:\n  a: {x: true}\n  a: {y: true}\n", "t")).toThrow(FileError);
  });

  it("theo luật của PyYAML: y, n, 1e3 là chữ; yes, on là true", () => {
    const text =
      "custom_fields:\n  t:\n    - { app: a, source: s, code: c, label: 1e3, kind: choice, choices: [Y, N] }\n";
    const read = readConfigFile(text, "t");
    expect(read.problems).toEqual([]);
    expect(read.custom_fields[0]?.row).toMatchObject({ label: "1e3", choices: ["Y", "N"] });
  });

  it("trùng mã trường tùy chỉnh của cùng bảng là dòng sai", () => {
    const text = `custom_fields:\n  t:\n    - ${JSON.stringify(field)}\n    - ${JSON.stringify({ ...field, label: "Khác" })}\n`;
    expect(readConfigFile(text, "t").problems.map((p) => p.where)).toEqual(["custom_fields.t[1]"]);
  });
});
