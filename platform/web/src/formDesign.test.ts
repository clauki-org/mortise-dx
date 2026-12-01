// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử trình thiết kế biểu mẫu (ADR 0096): bản thiết kế dựng từ phần chỉnh đã lưu và đổi ngược thành đúng phần
// chỉnh đó (formDesign.ts); trường tùy chỉnh chèn đúng vị trí và nhận cách hiện của org (withInputs); phần và nửa dòng
// thành bố cục vẽ (formLayout); uiSchema theo kiểu ô.

import { describe, expect, it } from "vitest";
import { mergeConfig, type Override } from "./configOverrides";
import { type CustomField, inputName, withInputs } from "./customFields";
import { type FormConfig, formLayout, formSchema } from "./formConfig";
import {
  addSection,
  designChanges,
  designOf,
  designOverrides,
  dropOn,
  moveField,
  placeField,
  removeField,
  sectionsOf,
  setLook,
} from "./formDesign";

const form: FormConfig = {
  title: "Tạo thư mục",
  fields: [
    { name: "code", label: "Mã", type: "string", required: true },
    { name: "name", label: "Tên", type: "string" },
    { name: "kind", label: "Loại", type: "choice", choices: [{ value: "a", label: "A" }] },
  ],
  submit: { label: "Tạo", insert: "app_x_folders" },
  done: { message: "Xong" },
};

const checkedOn: CustomField = {
  root_tenant_id: "root",
  source: "app_x_folders",
  code: "checked_on",
  label: "Ngày kiểm",
  kind: "date",
  choices: null,
  required: false,
};

/** Biểu mẫu sau khi trộn, như configEffective làm trên trang. */
const designFormOf = (overrides: Override[]) => mergeConfig("form", form, overrides).config as FormConfig;

const o = (kind: Override["kind"], target: string, value: unknown): Override => ({ kind, target, value });

describe("designOf và designOverrides", () => {
  it("không có phần chỉnh thì bản thiết kế là biểu mẫu gốc, trường tùy chỉnh ở cuối, không sinh phần chỉnh nào", () => {
    const design = designOf(form, [checkedOn], []);
    expect(design.placed).toEqual(["code", "name", "kind", "custom.checked_on"]);
    expect(design.available).toEqual([]);
    expect(designOverrides(design)).toEqual([]);
  });

  it("đọc lại phần chỉnh đã lưu thành đúng các phần chỉnh đó", () => {
    const saved = [
      o("hidden", "kind", true),
      o("section", "custom.checked_on", "Kiểm tra"),
      o("required", "custom.checked_on", true),
      o("width", "name", "half"),
      o("order", "custom.checked_on", 0),
      o("order", "code", 1),
      o("order", "name", 2),
    ];
    const design = designOf(form, [checkedOn], saved);
    expect(design.placed).toEqual(["custom.checked_on", "code", "name"]);
    expect(design.available).toEqual(["kind"]);
    expect(designOverrides(design)).toEqual(expect.arrayContaining(saved));
    expect(designOverrides(design)).toHaveLength(saved.length);
  });

  it("thêm trường tùy chỉnh vào một phần, đặt bắt buộc: biểu mẫu thật có ô bắt buộc trong phần đó", () => {
    let design = designOf(form, [checkedOn], []);
    design = addSection(design, "Kiểm tra");
    design = placeField(design, "custom.checked_on", "Kiểm tra", null);
    design = setLook(design, "custom.checked_on", { required: true });
    const overrides = designOverrides(design);
    expect(overrides).toEqual(
      expect.arrayContaining([o("section", "custom.checked_on", "Kiểm tra"), o("required", "custom.checked_on", true)]),
    );
    const shown = withInputs(designFormOf(overrides), [checkedOn]);
    expect(shown.fields.at(-1)).toMatchObject({
      name: inputName("checked_on"),
      type: "date",
      section: "Kiểm tra",
      required: true,
    });
    expect(formSchema(shown).schema.required).toContain(inputName("checked_on"));
  });
});

describe("thao tác trên bản thiết kế", () => {
  it("trường bắt buộc không bỏ khỏi biểu mẫu được; bắt buộc của gói không gỡ được", () => {
    const design = designOf(form, [], []);
    expect(removeField(design, "code")).toBe(design);
    expect(setLook(design, "code", { required: false })).toBe(design);
    expect(removeField(design, "name").available).toEqual(["name"]);
  });

  it("đưa xuống qua ranh giới phần thì vào phần bên cạnh trước, rồi mới đổi chỗ", () => {
    let design = designOf(form, [], []);
    design = placeField(design, "code", "Chung", null);
    expect(sectionsOf(design).map((s) => s.title)).toEqual(["", "Chung"]);
    design = moveField(design, "kind", 1);
    expect(design.fields.kind?.look.section).toBe("Chung");
    design = moveField(design, "kind", 1);
    expect(design.placed.slice(-2)).toEqual(["code", "kind"]);
  });

  it("kéo xuống thả lên một trường thì đứng sau trường đó", () => {
    const design = dropOn(designOf(form, [], []), "code", "name");
    expect(design.placed).toEqual(["name", "code", "kind"]);
    expect(dropOn(design, "kind", "name").placed).toEqual(["kind", "name", "code"]);
  });
});

describe("designChanges", () => {
  const place = { app: "x", item: "folder" };
  it("xóa phần chỉnh không còn cần, ghi phần chỉnh mới, bỏ qua phần không đổi và phần chỉnh của chính mục", () => {
    const saved = [
      { ...place, kind: "label" as const, target: "", value: "Mục" },
      { ...place, kind: "width" as const, target: "name", value: "half" },
      { ...place, kind: "help" as const, target: "name", value: "Cũ" },
    ];
    const changes = designChanges(place, saved, [o("width", "name", "half"), o("help", "name", "Mới")], (t) => t);
    expect(changes.map((c) => [c.type, "kind" in c ? c.kind : "", "target" in c ? c.target : ""])).toEqual([
      ["set", "help", "name"],
    ]);
    const cleared = designChanges(place, saved, [], (t) => t);
    expect(cleared.map((c) => c.type)).toEqual(["unset", "unset"]);
  });
});

describe("formLayout và kiểu ô", () => {
  it("trường liền nhau cùng phần vào một phần, hai trường nửa dòng liền nhau chung một dòng", () => {
    const config: FormConfig = {
      ...form,
      fields: [
        { name: "code", label: "Mã", type: "string", section: "A", width: "half" },
        { name: "name", label: "Tên", type: "string", section: "A", width: "half" },
        { name: "kind", label: "Loại", type: "string", section: "A", width: "half" },
        { name: "note", label: "Ghi chú", type: "string" },
      ],
    };
    expect(formLayout(config)).toEqual([{ title: "A", rows: [["code", "name"], ["kind"]] }, { rows: [["note"]] }]);
    expect(formSchema(config).uiSchema["ui:options"]).toEqual({ layout: formLayout(config) });
    expect(formSchema(form).uiSchema["ui:options"]).toBeUndefined();
  });

  it("kiểu ô của phần chỉnh thắng multiline của gói", () => {
    const config: FormConfig = {
      ...form,
      fields: [
        { name: "note", label: "Ghi chú", type: "string", multiline: true, widget: "text" },
        { name: "kind", label: "Loại", type: "choice", choices: [{ value: "a", label: "A" }], widget: "radio" },
      ],
    };
    const { uiSchema } = formSchema(config);
    expect(uiSchema.note).toEqual({});
    expect(uiSchema.kind).toEqual({ "ui:widget": "radio" });
  });
});

describe("withInputs với cách hiện của org", () => {
  it("chèn trường tùy chỉnh đúng vị trí, đổi nhãn, ẩn trường không bắt buộc, giữ trường bắt buộc dù bị ẩn", () => {
    const grade: CustomField = {
      ...checkedOn,
      code: "grade",
      label: "Hạng",
      kind: "choice",
      choices: ["A"],
      required: true,
    };
    const config: FormConfig = {
      ...form,
      custom_fields: { checked_on: { position: 1, label: "Ngày" }, grade: { hidden: true } },
    };
    const shown = withInputs(config, [checkedOn, grade]);
    expect(shown.fields.map((f) => f.label)).toEqual(["Mã", "Ngày", "Tên", "Loại", "Hạng"]);
    const hidden = withInputs({ ...form, custom_fields: { checked_on: { hidden: true } } }, [checkedOn]);
    expect(hidden.fields).toHaveLength(3);
  });
});
