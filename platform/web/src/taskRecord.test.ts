// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử cách màn hình việc tìm bản ghi của gói gắn với việc (step.record, ADR 0111): đúng mục danh mục, đúng khóa,
// không hiện gì khi thiếu khai báo, thiếu giá trị hay người xem không có mục.

import { describe, expect, it } from "vitest";
import type { MenuItem } from "./menu";
import { taskRecord } from "./taskRecord";
import type { StepConfig, Task } from "./workflow";

const task = {
  id: "t1",
  name: "Cho phép",
  process: "permit",
  step: "allow",
  due: null,
  category: null,
  processInstanceId: "p1",
  created: "2026-12-03T00:00:00Z",
  assignee: null,
  tenant: "dmt",
  variables: { permitId: "a/b", empty: "" },
} satisfies Task;

const item = (app: string, component: string, process?: string): MenuItem => ({
  app,
  app_name: app,
  item: "permits",
  label: "Phiếu",
  component,
  config: process ? { detail: { actions: [{ id: "x", label: "x", process, variables: {} }] } } : {},
  roles: null,
  icon: null,
  on_menu: true,
});

const step = (record: unknown): StepConfig => ({ actions: [], record }) as StepConfig;

describe("bản ghi của việc", () => {
  it("chọn danh mục có nút mở chính quy trình của việc khi hai gói cùng có mục", () => {
    const items = [item("other", "catalog"), item("ops", "catalog", "permit")];
    const found = taskRecord(items, task, step({ menu: "permits", variable: "permitId", show: true }));
    expect(found).toMatchObject({ key: "a/b", show: true, entry: { app: "ops" } });
  });

  it("không có liên kết khi biến trống, mục không phải danh mục hay người xem không có mục", () => {
    expect(taskRecord([item("ops", "catalog")], task, step({ menu: "permits", variable: "empty" }))).toBeUndefined();
    expect(taskRecord([item("ops", "form")], task, step({ menu: "permits", variable: "permitId" }))).toBeUndefined();
    expect(taskRecord([], task, step({ menu: "permits", variable: "permitId" }))).toBeUndefined();
    expect(taskRecord([item("ops", "catalog")], task, step(undefined))).toBeUndefined();
  });

  it("chỉ hiện chi tiết khi khai show", () => {
    const found = taskRecord([item("ops", "catalog")], task, step({ menu: "permits", variable: "permitId" }));
    expect(found?.show).toBe(false);
  });
});
