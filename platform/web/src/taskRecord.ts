// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bản ghi của gói gắn với một việc (step.record, contracts/workflow.schema.json, ADR 0111): mục danh mục nào chứa nó và
// khóa của dòng. TaskRecord.tsx vẽ chi tiết dòng ngay trên màn hình việc hay chỉ đặt liên kết tới nó. Hàm thuần, không
// React, để kiểm thử được.

import type { CatalogConfig } from "./catalog";
import type { MenuItem } from "./menu";
import type { StepConfig, Task } from "./workflow";

export type TaskRecordPlace = { entry: MenuItem; key: string; show: boolean };

/** Danh mục có nút mở quy trình `process` trên chi tiết dòng: nơi hồ sơ của việc được lập. */
const launches = (entry: MenuItem, process: string) =>
  ((entry.config as CatalogConfig | null)?.detail?.actions ?? []).some((action) => action?.process === process);

/**
 * Mục danh mục và khóa của bản ghi gắn với việc; undefined khi bước không khai record, biến chưa có giá trị hay người
 * xem không có mục đó trong menu (mục dành cho vai trò khác). Khai báo bước không mang tên gói, nên tìm mục theo id
 * trong menu; hai gói cùng có mục id đó thì chọn danh mục có nút mở chính quy trình của việc, vì hồ sơ được lập từ đó.
 */
export function taskRecord(items: MenuItem[], task: Task, step: StepConfig | undefined): TaskRecordPlace | undefined {
  const record = step?.record;
  if (typeof record?.menu !== "string" || typeof record.variable !== "string") return undefined;
  const value = task.variables[record.variable];
  if ((typeof value !== "string" && typeof value !== "number") || String(value).trim() === "") return undefined;
  const found = items.filter((entry) => entry.item === record.menu && entry.component === "catalog");
  const entry = found.find((candidate) => launches(candidate, task.process)) ?? found[0];
  return entry ? { entry, key: String(value), show: record.show === true } : undefined;
}
