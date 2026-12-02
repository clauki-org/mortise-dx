// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm "Xuất cấu hình" (configTransfer.ts), "Nhập cấu hình" (configTransferPlan.ts, configTransferWrite.ts) bằng
// hàm thuần. Mẫu dien-mat-troi do `make preset-export` ghi ra, nên phần sau dòng chú thích của bộ xuất là văn bản mà
// bộ xuất của giao diện phải ra từng byte khi đọc cùng các dòng đó.

import type { CombinedError } from "urql";
import { describe, expect, it } from "vitest";
import preset from "../../../presets/dien-mat-troi/preset.yaml?raw";
import {
  type ConfigRows,
  exportName,
  exportText,
  type Installed,
  MARKER,
  sectionsOf,
  uninstalled,
} from "./configTransfer";
import { readConfigFile } from "./configTransferCheck";
import { dependencyOrder, planImport } from "./configTransferPlan";
import { applySteps, INSERT, type Send } from "./configTransferWrite";

const installed: Installed[] = [
  { app: "supplies-commune", name: "Kho", requires: [] },
  { app: "field-ops", name: "Vận hành hiện trường", requires: ["supplies-commune"] },
  { app: "tasks", name: "Giao việc", requires: [] },
];

/** Dòng như GraphQL trả khi CSDL đã áp tệp: target rỗng, choices null, required false khi tệp bỏ trống. */
function rowsFrom(text: string, tenant: string): ConfigRows {
  const file = readConfigFile(text, tenant);
  return {
    overrides: file.overrides.map((entry) => entry.row),
    custom_fields: file.custom_fields.map((entry) => entry.row),
    apps: Object.fromEntries(file.apps.map((entry) => [entry.row.app, entry.row.enabled])),
  };
}

describe("xuất cấu hình", () => {
  it("ra đúng từng byte phần ba khóa mà make preset-export ghi vào mẫu dien-mat-troi", () => {
    const written = preset.slice(preset.indexOf(MARKER));
    expect(exportText(sectionsOf(rowsFrom(preset, "dmt"), "dmt", installed))).toBe(written);
  });

  it("xếp phần chỉnh theo gói, mục, loại, đích và khóa của giá trị; bỏ cột rỗng, gói không còn cài", () => {
    const rows: ConfigRows = {
      overrides: [
        { app: "tasks", item: "b", kind: "label", target: "", value: "Việc" },
        {
          app: "tasks",
          item: "a",
          kind: "threshold",
          target: "p.c",
          value: { warn_when: { lt: 1 }, bad_when: { lt: 0 } },
        },
        { app: "core", item: "home", kind: "label", target: "", value: "yes" },
        { app: "gone", item: "x", kind: "label", target: "", value: "Cũ" },
      ],
      custom_fields: [],
      apps: { tasks: false },
    };
    expect(uninstalled(rows, installed)).toEqual(["gone"]);
    expect(exportText(sectionsOf(rows, "tinh-mau", installed))).toBe(`${MARKER}
overrides:
  tinh-mau:
    - app: core
      item: home
      kind: label
      value: 'yes'
    - app: tasks
      item: a
      kind: threshold
      target: p.c
      value:
        bad_when:
          lt: 0
        warn_when:
          lt: 1
    - app: tasks
      item: b
      kind: label
      value: Việc
apps:
  tinh-mau:
    tasks: false
`);
  });

  it("đặt nháy đúng chỗ PyYAML đặt: y, N, 1e3 để trơn; yes, 1.5e+3 trong nháy", () => {
    const field = { app: "tasks", source: "s", code: "c", kind: "choice", required: false };
    const rows: ConfigRows = {
      overrides: [],
      custom_fields: [{ ...field, label: "1e3", choices: ["y", "N", "yes", "1.5e+3"] }],
      apps: {},
    };
    expect(exportText(sectionsOf(rows, "t", installed))).toContain(
      "      label: 1e3\n      kind: choice\n      choices:\n        - y\n        - N\n        - 'yes'\n        - '1.5e+3'\n",
    );
  });

  it("org chưa chỉnh gì thì tệp rỗng, nhập lại không có thay đổi; tên tệp theo tenant gốc", () => {
    const empty: ConfigRows = { overrides: [], custom_fields: [], apps: {} };
    const text = exportText(sectionsOf(empty, "tinh-mau", installed));
    expect(text).toBe(`${MARKER}\n{}\n`);
    expect(planImport(readConfigFile(text, "tinh-mau"), empty, installed).steps).toEqual([]);
    expect(readConfigFile(MARKER, "tinh-mau").tenant).toBe("tinh-mau");
    expect(exportName("tinh-mau")).toBe("cau-hinh-tinh-mau.yaml");
  });
});

const file = `overrides:
  dmt:
    - { app: tasks, item: list, kind: label, target: title, value: Tên việc }
    - { app: tasks, item: page, kind: variant, target: board, value: kanban }
    - { app: tasks, item: page, kind: block, target: board, value: true }
    - { app: gone, item: x, kind: label, value: Cũ }
custom_fields:
  dmt:
    - { app: tasks, source: app_tasks_items, code: due, label: Hạn, kind: date }
apps:
  dmt:
    supplies-commune: false
    field-ops: false
    tasks: true
`;

describe("nhập cấu hình", () => {
  it("xuất rồi nhập lại trên cùng bản cài thì không có lệnh ghi nào", () => {
    const rows = rowsFrom(file, "dmt");
    const text = exportText(sectionsOf(rows, "tinh-mau", installed));
    const plan = planImport(readConfigFile(text, "tinh-mau"), rows, installed);
    expect(plan.steps).toEqual([]);
    expect(plan.same).toBe(7);
  });

  it("ghi theo thứ tự của steps(): trường, khối trước phần chỉnh khác, gói tắt theo thứ tự ngược gói cần", () => {
    const empty: ConfigRows = { overrides: [], custom_fields: [], apps: {} };
    const plan = planImport(readConfigFile(file, "tinh-mau"), empty, installed);
    expect(plan.steps.map((step) => step.where)).toEqual([
      "custom_fields.dmt[0]",
      "overrides.dmt[2]",
      "overrides.dmt[0]",
      "overrides.dmt[1]",
      "apps.dmt.tasks",
      "apps.dmt.field-ops",
      "apps.dmt.supplies-commune",
    ]);
    expect(plan.skipped.map((entry) => entry.where)).toEqual(["overrides.dmt[3]"]);
    expect(plan.steps[0]?.columns).toEqual({
      app: "tasks",
      source: "app_tasks_items",
      code: "due",
      label: "Hạn",
      kind: "date",
      choices: null,
      required: false,
    });
    expect(dependencyOrder(["field-ops", "supplies-commune"], installed)).toEqual(["supplies-commune", "field-ops"]);
  });

  it("phần chỉnh của trình thiết kế biểu mẫu xuất rồi nhập lại không đổi; trường tùy chỉnh ghi trước đích custom.<mã>", () => {
    const designed = `overrides:
  dmt:
    - { app: tasks, item: task, kind: section, target: custom.due, value: Kiểm tra }
    - { app: tasks, item: task, kind: required, target: custom.due, value: true }
    - { app: tasks, item: task, kind: widget, target: description, value: text }
custom_fields:
  dmt:
    - { app: tasks, source: app_tasks_items, code: due, label: Hạn, kind: date }
`;
    const rows = rowsFrom(designed, "dmt");
    const text = exportText(sectionsOf(rows, "dmt", installed));
    const again = planImport(readConfigFile(text, "dmt"), rows, installed);
    expect(again.steps).toEqual([]);
    const empty: ConfigRows = { overrides: [], custom_fields: [], apps: {} };
    const plan = planImport(readConfigFile(text, "dmt"), empty, installed);
    expect(plan.steps.map((step) => step.table)).toEqual([
      "custom_fields",
      "config_overrides",
      "config_overrides",
      "config_overrides",
    ]);
    expect(plan.steps.map((step) => step.text)).toContain("Giao việc, mục task: đặt custom.due là bắt buộc");
  });

  it("dòng đã có với giá trị khác được giữ nguyên, kèm giá trị đang dùng", () => {
    const rows = rowsFrom(file, "dmt");
    const first = rows.overrides[0];
    if (first) first.value = "Tiêu đề";
    rows.apps.tasks = false;
    const plan = planImport(readConfigFile(file, "dmt"), rows, installed);
    expect(plan.steps).toEqual([]);
    expect(plan.kept.map((entry) => entry.text)).toEqual([
      'Giao việc, mục list: nhãn của title thành "Tên việc"; đang dùng: "Tiêu đề"',
      "Bật ứng dụng Giao việc; đang dùng: tắt",
    ]);
  });
});

describe("applySteps", () => {
  const steps = planImport(
    readConfigFile(file, "dmt"),
    { overrides: [], custom_fields: [], apps: {} },
    installed,
  ).steps;
  const refused = { graphQLErrors: [{ message: "Check constraint violation. Phần chỉnh cấu hình: sai đích" }] };

  it("dừng ở dòng đầu tiên bị từ chối, báo lời của CSDL, không gửi dòng sau", async () => {
    const sent: string[] = [];
    const send: Send = async (_query, variables) => {
      sent.push(JSON.stringify(variables));
      if (sent.length === 3) return { error: refused as unknown as CombinedError };
      return { data: { result: sent.length === 2 ? null : { ok: true } } };
    };
    const outcome = await applySteps(steps, send);
    expect(sent).toHaveLength(3);
    expect(outcome.written.map((step) => step.where)).toEqual(["custom_fields.dmt[0]"]);
    expect(outcome.kept.map((step) => step.where)).toEqual(["overrides.dmt[2]"]);
    expect(outcome.failed?.step.where).toBe("overrides.dmt[0]");
    expect(outcome.failed?.message).toBe("Phần chỉnh cấu hình: sai đích");
  });

  it("chỉ thêm, không sửa dòng đã có", () => {
    for (const query of Object.values(INSERT)) expect(query).toContain("update_columns: []");
  });
});
