// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Mô hình của trình thiết kế biểu mẫu (ADR 0096), không có React để kiểm thử bằng hàm thuần. Bản thiết kế dựng từ
// cấu hình gốc của gói, định nghĩa trường tùy chỉnh và phần chỉnh đã lưu, bằng đúng mergeConfig() và withInputs() mà
// biểu mẫu thật dùng; khi lưu, nó đổi ngược thành phần chỉnh của org (platform.config_overrides) rồi so với phần đã
// lưu để ra các thay đổi của editDraft.ts. Giao diện ở FormDesigner.tsx, FormDesignCanvas.tsx.

import {
  CUSTOM_TARGET,
  FORM_KINDS,
  type ItemOverride,
  mergeConfig,
  type Override,
  widgetsFor,
} from "./configOverrides";
import { type CustomField, inputName, withInputs } from "./customFields";
import type { Change } from "./editDraft";
import type { FormConfig, FormField } from "./formConfig";

export type Look = {
  label: string;
  /** Rỗng là không có gợi ý */
  help: string;
  /** Rỗng là không thuộc phần nào */
  section: string;
  width: "full" | "half";
  /** Rỗng là trường chỉ có ô mặc định */
  widget: string;
  required: boolean;
};

export type DesignField = {
  /** Tên trường của gói, hay custom.<mã> */
  target: string;
  custom: boolean;
  type: FormField["type"];
  widgets: string[];
  /** Cách hiện khi không có phần chỉnh nào */
  base: Look;
  look: Look;
};

export type Design = {
  fields: Record<string, DesignField>;
  /** Trường trên biểu mẫu theo thứ tự */
  placed: string[];
  /** Trường đang ẩn, kéo vào biểu mẫu được */
  available: string[];
  /** Phần vừa tạo chưa có trường nào; lưu thì bỏ đi vì phần chỉ là tên trên trường */
  empty: string[];
};

const FIELD_KINDS = new Set<string>(["label", "hidden", "order", ...FORM_KINDS]);
const customTarget = (code: string) => `${CUSTOM_TARGET}${code}`;

/** Phần chỉnh của trình thiết kế trong phần chỉnh của mục: mọi loại trên trường, không gồm chính mục menu. */
export const fieldOverrides = (own: ItemOverride[]) =>
  own.filter((row) => row.target !== "" && FIELD_KINDS.has(row.kind));

function lookOf(field: FormField): Look {
  const widgets = widgetsFor(field.type, field.source !== undefined);
  const fallback = widgets.length === 0 ? "" : field.multiline ? "textarea" : (widgets[0] as string);
  return {
    label: field.label,
    help: field.help ?? "",
    section: field.section ?? "",
    width: field.width ?? "full",
    widget: field.widget && widgets.includes(field.widget) ? field.widget : fallback,
    required: field.required === true,
  };
}

/** Biểu mẫu như người dùng thấy, theo tên ô; ô trường tùy chỉnh đổi về đích custom.<mã>. */
function shownFields(base: FormConfig, overrides: Override[], definitions: CustomField[]) {
  const merged = mergeConfig("form", base, overrides).config as FormConfig;
  const shown = withInputs(merged, definitions);
  const byInput = new Map(definitions.map((field) => [inputName(field.code), customTarget(field.code)]));
  return shown.fields.map((field) => ({ target: byInput.get(field.name) ?? field.name, field }));
}

/** Bản thiết kế của biểu mẫu sau các phần chỉnh `overrides` (đã lưu, hay bản nháp). */
export function designOf(base: FormConfig, definitions: CustomField[], overrides: Override[]): Design {
  const before = new Map(shownFields(base, [], definitions).map((entry) => [entry.target, entry.field]));
  // Trường ẩn không có trong biểu mẫu đã trộn: cách hiện của nó lấy từ bản không ẩn gì.
  const visible = overrides.filter((o) => o.kind !== "hidden");
  const unhidden = new Map(shownFields(base, visible, definitions).map((entry) => [entry.target, entry.field]));
  const now = shownFields(base, overrides, definitions);
  const fields: Record<string, DesignField> = {};
  for (const [target, field] of before) {
    const current = unhidden.get(target) ?? field;
    fields[target] = {
      target,
      custom: target.startsWith(CUSTOM_TARGET),
      type: field.type,
      widgets: widgetsFor(field.type, field.source !== undefined),
      base: lookOf(field),
      look: lookOf(current),
    };
  }
  const placed = now.map((entry) => entry.target).filter((target) => target in fields);
  return { fields, placed, available: Object.keys(fields).filter((t) => !placed.includes(t)), empty: [] };
}

/**
 * Định nghĩa trường tùy chỉnh vừa thêm (hay vừa xóa) trong lúc thiết kế: trường mới đứng cuối biểu mẫu như khi chưa
 * chỉnh gì, trường đã xóa rời bản thiết kế. Phần còn lại giữ nguyên điều quản trị đang sắp.
 */
export function withDefinitions(design: Design, base: FormConfig, definitions: CustomField[]): Design {
  const fresh = designOf(base, definitions, []);
  const known = new Set(Object.keys(fresh.fields));
  const added = Object.keys(fresh.fields).filter((target) => !(target in design.fields));
  const fields = Object.fromEntries(
    Object.entries({ ...design.fields, ...Object.fromEntries(added.map((t) => [t, fresh.fields[t]])) }).filter(
      ([target]) => known.has(target),
    ),
  ) as Record<string, DesignField>;
  return {
    ...design,
    fields,
    placed: [...design.placed.filter((t) => known.has(t)), ...added],
    available: design.available.filter((t) => known.has(t)),
  };
}

/** Bỏ khoảng trắng đầu, cuối của chữ người nhập: CSDL từ chối chữ chỉ có khoảng trắng. */
const clean = (text: string) => text.trim();

/** Phần chỉnh mà bản thiết kế cần, chỉ điều khác với cách hiện mặc định. */
export function designOverrides(design: Design): Override[] {
  const rows: Override[] = [];
  const reordered = design.placed.join("\u0000") !== defaultOrder(design).join("\u0000");
  for (const field of Object.values(design.fields)) {
    const { base, look, target } = field;
    if (design.available.includes(target)) {
      rows.push({ kind: "hidden", target, value: true });
      continue;
    }
    if (clean(look.label) !== "" && clean(look.label) !== base.label)
      rows.push({ kind: "label", target, value: clean(look.label) });
    if (clean(look.help) !== "" && clean(look.help) !== base.help)
      rows.push({ kind: "help", target, value: clean(look.help) });
    if (clean(look.section) !== "" && clean(look.section) !== base.section)
      rows.push({ kind: "section", target, value: clean(look.section) });
    if (look.width !== base.width) rows.push({ kind: "width", target, value: look.width });
    if (look.widget !== base.widget && field.widgets.includes(look.widget))
      rows.push({ kind: "widget", target, value: look.widget });
    if (look.required && !base.required) rows.push({ kind: "required", target, value: true });
  }
  // Đổi thứ tự thì ghi số cho mọi trường trên biểu mẫu, như ordered() đòi: kết quả không phụ thuộc thứ tự gốc.
  if (reordered)
    rows.push(...design.placed.map((target, index): Override => ({ kind: "order", target, value: index })));
  return rows;
}

/**
 * Thứ tự mặc định của các trường đang hiện: thứ tự khóa của `fields`, tức trường gói theo thứ tự gói khai rồi trường
 * tùy chỉnh theo lúc tạo (designOf, withDefinitions dựng theo thứ tự đó).
 */
const defaultOrder = (design: Design) => Object.keys(design.fields).filter((target) => design.placed.includes(target));

const KIND_NOTES: Record<string, string> = {
  label: "nhãn",
  hidden: "ẩn",
  order: "thứ tự",
  section: "phần",
  width: "độ rộng",
  required: "bắt buộc",
  help: "gợi ý",
  widget: "kiểu ô",
};

/**
 * Thay đổi để phần chỉnh đã lưu của mục thành đúng `wanted`: xóa dòng không còn cần, ghi dòng mới hay dòng đổi giá
 * trị. Chỉ đụng phần chỉnh trên trường; nhãn, ẩn, thứ tự của chính mục menu giữ nguyên.
 */
export function designChanges(
  place: { app: string; item: string },
  saved: ItemOverride[],
  wanted: Override[],
  labelOf: (target: string) => string,
): Change[] {
  const own = fieldOverrides(saved.filter((row) => row.app === place.app && row.item === place.item));
  const same = (a: Override, b: Override) => a.kind === b.kind && a.target === b.target;
  const note = (o: Override) => `${KIND_NOTES[o.kind] ?? o.kind} của "${labelOf(o.target)}"`;
  const changes: Change[] = own
    .filter((row) => !wanted.some((w) => same(w, row)))
    .map((row) => ({ type: "unset", ...place, kind: row.kind, target: row.target, note: `Bỏ ${note(row)}` }));
  for (const row of wanted) {
    const now = own.find((o) => same(o, row));
    if (now && JSON.stringify(now.value) === JSON.stringify(row.value)) continue;
    changes.push({
      type: "set",
      ...place,
      kind: row.kind,
      target: row.target,
      value: row.value,
      note: `Đặt ${note(row)}`,
    });
  }
  return changes;
}

/** Nhóm trường liền nhau cùng tên phần, như formLayout() vẽ; phần rỗng vừa tạo đứng cuối. */
export function sectionsOf(design: Design): { title: string; targets: string[] }[] {
  const groups: { title: string; targets: string[] }[] = [];
  for (const target of design.placed) {
    const title = design.fields[target]?.look.section ?? "";
    const last = groups.at(-1);
    if (last && last.title === title) last.targets.push(target);
    else groups.push({ title, targets: [target] });
  }
  return [...groups, ...design.empty.map((title) => ({ title, targets: [] }))];
}

const withLook = (design: Design, target: string, patch: Partial<Look>): Design => {
  const field = design.fields[target];
  if (!field) return design;
  return { ...design, fields: { ...design.fields, [target]: { ...field, look: { ...field.look, ...patch } } } };
};

/** Đổi cách hiện của một trường từ ô thuộc tính. Bắt buộc của gói không bỏ được. */
export function setLook(design: Design, target: string, patch: Partial<Look>): Design {
  const field = design.fields[target];
  if (!field) return design;
  if (patch.required === false && field.base.required) return design;
  if (patch.required === true && field.type === "boolean") return design;
  return withLook(design, target, patch);
}

/**
 * Đặt trường vào biểu mẫu ngay trước trường `before` (null là cuối phần `section`), trong phần `section`. Kéo thả,
 * nút "Thêm" và ô "Phần" đều đi qua đây.
 */
export function placeField(design: Design, target: string, section: string, before: string | null): Design {
  if (!(target in design.fields) || target === before) return design;
  const placed = design.placed.filter((t) => t !== target);
  let index = before === null ? -1 : placed.indexOf(before);
  if (index < 0) {
    const inSection = placed.map((t, i) => [t, i] as const).filter(([t]) => design.fields[t]?.look.section === section);
    index = inSection.length > 0 ? (inSection.at(-1)?.[1] ?? placed.length - 1) + 1 : placed.length;
  }
  placed.splice(index, 0, target);
  const next = withLook(design, target, { section });
  return {
    ...next,
    placed,
    available: design.available.filter((t) => t !== target),
    empty: design.empty.filter((title) => title !== section),
  };
}

/** Đưa trường ra khỏi biểu mẫu (ẩn). Trường bắt buộc không ẩn được: biểu mẫu sẽ không bao giờ gửi được. */
export function removeField(design: Design, target: string): Design {
  const field = design.fields[target];
  if (!field || field.look.required || !design.placed.includes(target)) return design;
  return { ...design, placed: design.placed.filter((t) => t !== target), available: [...design.available, target] };
}

/**
 * Đưa trường lên (step -1) hay xuống (step 1) một bậc, cho người dùng bàn phím. Trường đứng đầu hay cuối một phần thì
 * bước đầu tiên chỉ đưa nó sang phần bên cạnh, chưa đổi chỗ với trường nào.
 */
export function moveField(design: Design, target: string, step: -1 | 1): Design {
  const index = design.placed.indexOf(target);
  const neighbour = design.placed[index + step];
  const field = design.fields[target];
  if (index < 0 || neighbour === undefined || !field) return design;
  const section = design.fields[neighbour]?.look.section ?? "";
  if (section !== field.look.section) return withLook(design, target, { section });
  const placed = [...design.placed];
  placed[index] = neighbour;
  placed[index + step] = target;
  return { ...design, placed };
}

/** Thêm một phần rỗng; kéo hay chuyển trường vào thì phần mới có trên biểu mẫu. */
export function addSection(design: Design, title: string): Design {
  const name = clean(title);
  const taken = sectionsOf(design).some((section) => section.title === name);
  return name === "" || taken ? design : { ...design, empty: [...design.empty, name] };
}

/** Đổi tên một phần: mọi trường của phần đó nhận tên mới. */
export function renameSection(design: Design, from: string, to: string): Design {
  const name = clean(to);
  if (name === "" || from === name) return design;
  let next = { ...design, empty: design.empty.map((title) => (title === from ? name : title)) };
  for (const target of design.placed)
    if (design.fields[target]?.look.section === from) next = withLook(next, target, { section: name });
  return next;
}

/**
 * Thả trường lên thẻ của trường `over`: vào phần của `over`, đứng trước nó; kéo xuống trong biểu mẫu thì đứng sau nó,
 * như danh sách kéo thả thường làm.
 */
export function dropOn(design: Design, target: string, over: string): Design {
  const section = design.fields[over]?.look.section ?? "";
  const from = design.placed.indexOf(target);
  const to = design.placed.indexOf(over);
  if (from < 0 || to < 0 || from > to) return placeField(design, target, section, over);
  const next = design.placed[to + 1];
  const sameSection = next !== undefined && design.fields[next]?.look.section === section;
  return placeField(design, target, section, sameSection ? next : null);
}
