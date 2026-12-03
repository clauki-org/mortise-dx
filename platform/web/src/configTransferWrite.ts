// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ghi các lệnh của "Nhập cấu hình" (configTransferPlan.ts) qua GraphQL bằng vai trò tenant_admin, mỗi dòng một
// request, theo đúng thứ tự. Một request cho cả tệp là một giao dịch: dòng bị từ chối làm mọi dòng trước đó quay lui,
// và lời "đã ghi các dòng sau" thành sai. Trigger của CSDL (config_overrides_guard, custom_fields_guard,
// app_states_guard) vẫn là nơi kiểm cuối; dòng đầu tiên bị từ chối thì dừng, không gửi dòng nào sau nó, như
// `scripts/preset-config.py apply`.

import type { CombinedError } from "urql";
import { refusalText } from "./apps";
import type { Step, Table } from "./configTransferPlan";
import { definitionError } from "./customFieldsAdmin";

// update_columns rỗng là ON CONFLICT DO NOTHING: dòng đã có giữ nguyên như bộ cài (ADR 0075). Muốn nhập ghi đè thì
// đổi ở đây, cho planImport() gửi cả dòng "đã có, giữ nguyên", và xét quyền update trong tables.yaml.
const ON_CONFLICT_COLUMNS = "[]";

const insert = (table: Table, returning: string) =>
  `mutation($object: platform_${table}_insert_input!) { result: insert_platform_${table}_one(` +
  `object: $object, on_conflict: { constraint: ${table}_pkey, update_columns: ${ON_CONFLICT_COLUMNS} }) ` +
  `{ ${returning} } }`;

export const INSERT: Record<Table, string> = {
  custom_fields: insert("custom_fields", "source code"),
  config_overrides: insert("config_overrides", "app item kind target"),
  app_states: insert("app_states", "app enabled"),
};

export type Send = (
  query: string,
  variables: Record<string, unknown>,
) => Promise<{ data?: { result: unknown } | null; error?: CombinedError }>;

export type Outcome = {
  written: Step[];
  /** Dòng đã có từ trước (ai đó ghi giữa lúc xem trước và lúc áp), giữ nguyên */
  kept: Step[];
  failed?: { step: Step; message: string };
};

/** Lời của CSDL khi từ chối một dòng; lỗi mạng hay phiên hết hạn thì nói cách làm tiếp. */
export function rejection(table: Table, error: CombinedError): string {
  if (table === "custom_fields") return definitionError(error);
  if (error.networkError) return "Không kết nối được máy chủ. Kiểm tra mạng rồi bấm Áp dụng lại.";
  return refusalText(error) ?? "Máy chủ từ chối dòng này. Thử lại; nếu vẫn lỗi, báo bộ phận kỹ thuật.";
}

export async function applySteps(steps: Step[], send: Send): Promise<Outcome> {
  const outcome: Outcome = { written: [], kept: [] };
  for (const step of steps) {
    const result = await send(INSERT[step.table], { object: step.columns });
    if (result.error) return { ...outcome, failed: { step, message: rejection(step.table, result.error) } };
    // Xung đột với dòng đã có thì Hasura trả null thay vì dòng vừa ghi.
    if (result.data?.result) outcome.written.push(step);
    else outcome.kept.push(step);
  }
  return outcome;
}
