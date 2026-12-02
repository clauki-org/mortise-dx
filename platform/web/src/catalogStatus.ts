// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Cột tiến độ hồ sơ trên danh sách của thành phần danh mục (list.status, ADR 0110): dòng nào đã có hồ sơ của quy trình
// gói khai, hồ sơ mới nhất đang ở bước nào hay đã kết thúc ra sao, hiện thành nhãn có màu theo chữ gói đặt cho từng
// bước. Tiến độ đọc từ workflow-api (GET /v1/workflow/processes/{key}/record-status) bằng khóa của các dòng đang hiện;
// cột không có trong bảng nên không tìm, lọc, sắp hay xuất theo nó. Phần vẽ ở CatalogRows.tsx, phần gọi ở
// useRecordStatus.ts.

import { callApi } from "./api";
import type { Row } from "./catalog";
import { TONES, type Tone } from "./tones";

/** Chữ và nghĩa màu của một trạng thái */
export type StatusLabel = { label: string; tone?: Tone };

export type StatusConfig = {
  label: string;
  process: string;
  /** Biến của quy trình chứa khóa của dòng, như nút trên chi tiết đã chép vào */
  variable: string;
  /** Dòng chưa có hồ sơ; bỏ trống là ô trống */
  none?: StatusLabel;
  /** id của userTask -> nhãn khi hồ sơ đang chờ ở bước đó */
  steps?: Record<string, StatusLabel>;
  /** id của endEvent -> nhãn khi hồ sơ kết thúc ở đó */
  ended?: Record<string, StatusLabel>;
};

/** Một mục của workflow-api: hồ sơ mới nhất của một giá trị */
export type RecordStatus = {
  value: string;
  state: "open" | "ended" | "stopped";
  steps: string[];
  outcome: string | null;
};

// Bước hay sự kiện kết thúc gói chưa đặt chữ (ví dụ thêm bằng trình thiết kế quy trình) vẫn có nhãn đúng nghĩa.
const OPEN: StatusLabel = { label: "Đang xử lý", tone: "info" };
const ENDED: StatusLabel = { label: "Đã xong", tone: "neutral" };
const STOPPED: StatusLabel = { label: "Đã dừng", tone: "neutral" };

/** Nhãn của một dòng; undefined khi ô để trống (chưa có hồ sơ mà gói không khai none). */
export function statusLabel(config: StatusConfig, status: RecordStatus | undefined): StatusLabel | undefined {
  if (!status) return config.none;
  if (status.state === "stopped") return STOPPED;
  if (status.state === "ended") return (status.outcome && config.ended?.[status.outcome]) || ENDED;
  const step = status.steps.find((id) => config.steps?.[id]);
  return step ? config.steps?.[step] : OPEN;
}

/** Khóa (cột key) của các dòng đang hiện, dạng chữ như biến của quy trình, không trùng, theo thứ tự. */
export function statusValues(key: string, rows: Row[]): string[] {
  return [
    ...new Set(
      rows
        .map((row) => row[key])
        .filter((v) => v !== null && v !== undefined && v !== "")
        .map(String),
    ),
  ];
}

export function fetchRecordStatus(token: string | undefined, config: StatusConfig, values: string[]) {
  const query = new URLSearchParams([["variable", config.variable], ...values.map((value) => ["value", value])]);
  return callApi<{ items: RecordStatus[] }>(
    `/v1/workflow/processes/${encodeURIComponent(config.process)}/record-status?${query}`,
    token,
  );
}

const IDENTIFIER = /^[A-Za-z_][A-Za-z0-9_]*$/;
const SLUG = /^[A-Za-z_][A-Za-z0-9_.-]*$/;

/** Lỗi của list.status mà giao diện kiểm lại lúc chạy; nhãn sai thì vẽ ra chữ hay màu không đoán được. */
export function statusProblems(config: StatusConfig | undefined): string[] {
  if (config === undefined) return [];
  const problems: string[] = [];
  if (typeof config.label !== "string" || !/\S/.test(config.label)) problems.push("list.status cần label");
  if (typeof config.process !== "string" || !SLUG.test(config.process)) problems.push("list.status.process sai");
  if (typeof config.variable !== "string" || !IDENTIFIER.test(config.variable)) {
    problems.push("list.status.variable sai");
  }
  const labels = [
    ...(config.none ? [config.none] : []),
    ...Object.values(config.steps ?? {}),
    ...Object.values(config.ended ?? {}),
  ];
  for (const item of labels) {
    if (typeof item?.label !== "string" || !/\S/.test(item.label)) problems.push("list.status: nhãn cần chữ");
    else if (item.tone !== undefined && !TONES.includes(item.tone))
      problems.push(`list.status: tone "${item.tone}" lạ`);
  }
  return problems;
}
