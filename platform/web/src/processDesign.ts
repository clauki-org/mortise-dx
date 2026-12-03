// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Thiết kế quy trình" (ADR 0102): kiểu và lời gọi /v1/workflow/process-designs theo
// contracts/workflow-api.openapi.json, cùng các hàm thuần sửa danh sách bước. Trình duyệt chỉ gửi danh sách bước;
// workflow-api kiểm, sinh BPMN và deploy. Bước đã có (có trong bản đang dùng) giữ trường và nút quyết định của nó.

import { callApi } from "./api";

export type Decision = { variable: string; end_id: string; end_name: string; end_notify?: string | null };
export type TaskStep = {
  kind: "task";
  id: string;
  name: string;
  role: string | null;
  authority: boolean;
  four_eyes: boolean;
  due: string | null;
  fields: string[];
  notify?: string | null;
  notify_initiator?: string | null;
  decision: Decision | null;
};
export type WaitStep = { kind: "wait"; id: string; name: string; duration: string };
export type Operator = "==" | "!=" | ">" | ">=" | "<" | "<=";
export type BranchStep = {
  kind: "branch";
  id: string;
  variable: string;
  op: Operator;
  value: boolean | number | string;
  steps: (TaskStep | WaitStep)[];
};
export type Step = TaskStep | WaitStep | BranchStep;
export type ProcessDesign = {
  name: string;
  seal: boolean;
  steps: Step[];
  end_id: string;
  end_name: string;
  end_notify?: string | null;
};

export type ProcessSummary = {
  key: string;
  name: string;
  version: number;
  editable: boolean;
  reason: string | null;
  designed: boolean;
};
export type DesignHistory = {
  action: "deploy" | "restore";
  actor: string;
  from_version: number;
  deployment: string;
  tenants: string[];
  failed: string | null;
  at: string;
};
export type ProcessDesignView = ProcessSummary & {
  design: ProcessDesign | null;
  nodes: { id: string; kind: "task" | "wait" | "end"; name: string }[];
  roles: string[];
  history: DesignHistory[];
  /** Mã bước đã có khai báo, kể cả bước đã bỏ: bước mới không dùng lại, máy chủ từ chối nếu nút khác */
  taken: string[];
};
export type DesignDeployed = { key: string; version: number; tenants: string[]; changed: boolean };

const BASE = "/v1/workflow/process-designs";
const at = (key: string) => `${BASE}/${encodeURIComponent(key)}`;

export const fetchDesigns = (token: string | undefined) =>
  callApi<{ processes: ProcessSummary[] }>(BASE, token).then((body) => body.processes);
export const fetchDesign = (token: string | undefined, key: string) => callApi<ProcessDesignView>(at(key), token);
export const saveDesign = (token: string | undefined, key: string, version: number, design: ProcessDesign) =>
  callApi<DesignDeployed>(at(key), token, { method: "PUT", body: JSON.stringify({ version, design }) });
export const restoreDesign = (token: string | undefined, key: string, version: number) =>
  callApi<DesignDeployed>(`${at(key)}/restore`, token, { method: "POST", body: JSON.stringify({ version }) });

/** Vị trí của một bước: [i] ở danh sách chính, [i, j] là bước thứ j trong nhánh rẽ ở vị trí i. */
export type Path = [number] | [number, number];

/** Mọi mã đang dùng (bước, điểm kết thúc), để mã mới không trùng. */
export function usedIds(design: ProcessDesign): Set<string> {
  const ids = new Set([design.end_id]);
  const add = (step: Step) => {
    ids.add(step.id);
    if (step.kind === "task" && step.decision) ids.add(step.decision.end_id);
    if (step.kind === "branch") step.steps.forEach(add);
  };
  design.steps.forEach(add);
  return ids;
}

/** Mã mới dạng `<tiền tố>_<số>`: chữ, số, gạch dưới như mã bước mà máy chủ nhận; bỏ qua mã trong `taken`. */
export function freshId(design: ProcessDesign, prefix: string, taken: readonly string[] = []): string {
  const ids = new Set([...usedIds(design), ...taken]);
  let n = 1;
  while (ids.has(`${prefix}_${n}`)) n += 1;
  return `${prefix}_${n}`;
}

export function newTask(design: ProcessDesign, taken: readonly string[] = []): TaskStep {
  return {
    kind: "task",
    id: freshId(design, "step", taken),
    name: "Bước mới",
    role: "manager",
    authority: false,
    four_eyes: false,
    due: null,
    fields: ["comment"],
    decision: null,
  };
}

export const newWait = (design: ProcessDesign, taken: readonly string[] = []): WaitStep => ({
  kind: "wait",
  id: freshId(design, "wait", taken),
  name: "Chờ",
  duration: "P1D",
});

export const newBranch = (design: ProcessDesign, taken: readonly string[] = []): BranchStep => ({
  kind: "branch",
  id: freshId(design, "branch", taken),
  variable: "amount",
  op: ">",
  value: 0,
  steps: [newTask(design, taken)],
});

/**
 * Bật, tắt nút Duyệt, Trả lại: biến quyết định là trường của bước, và bước quyết định luôn bật người lập không tự
 * duyệt.
 */
export function withDecision(task: TaskStep, on: boolean, design: ProcessDesign): TaskStep {
  if (!on) {
    const variable = task.decision?.variable;
    return { ...task, decision: null, fields: task.fields.filter((name) => name !== variable) };
  }
  const variable = `approved_${task.id}`;
  return {
    ...task,
    four_eyes: true,
    fields: task.fields.includes(variable) ? task.fields : [...task.fields, variable],
    decision: { variable, end_id: freshId(design, "returned"), end_name: "Trả lại" },
  };
}

/** Bước ở `path`; đường dẫn ngoài danh sách thì ném lỗi, vì giao diện chỉ dựng đường dẫn từ chính danh sách. */
export function stepAt(design: ProcessDesign, path: Path): Step {
  const outer = design.steps[path[0]];
  const found = path.length === 1 || outer?.kind !== "branch" ? outer : outer.steps[path[1]];
  if (!found) throw new Error(`Không có bước ở vị trí ${path.join(".")}`);
  return found;
}

/** Sửa danh sách chứa `path` (danh sách chính hay danh sách trong nhánh) bằng `change`. */
function editList(design: ProcessDesign, path: Path, change: (list: Step[], index: number) => Step[]): ProcessDesign {
  if (path.length === 1) return { ...design, steps: change(design.steps, path[0]) };
  const steps = design.steps.map((step, i) => {
    if (i !== path[0] || step.kind !== "branch") return step;
    return { ...step, steps: change(step.steps, path[1]) as (TaskStep | WaitStep)[] };
  });
  return { ...design, steps };
}

export const replaceAt = (design: ProcessDesign, path: Path, next: Step) =>
  editList(design, path, (list, i) => list.map((step, j) => (j === i ? next : step)));

export const removeAt = (design: ProcessDesign, path: Path) =>
  editList(design, path, (list, i) => list.filter((_, j) => j !== i));

/** Đổi chỗ với bước liền trên (delta -1) hay liền dưới (+1); ra ngoài danh sách thì giữ nguyên. */
export const moveAt = (design: ProcessDesign, path: Path, delta: -1 | 1) =>
  editList(design, path, (list, i) => {
    const j = i + delta;
    if (j < 0 || j >= list.length) return list;
    const copy = [...list];
    const [moved] = copy.splice(i, 1);
    if (moved) copy.splice(j, 0, moved);
    return copy;
  });

/** Thêm bước vào cuối danh sách chính, hay vào cuối nhánh rẽ ở vị trí `branch`. */
export function append(design: ProcessDesign, step: Step, branch?: number): ProcessDesign {
  if (branch === undefined) return { ...design, steps: [...design.steps, step] };
  const steps = design.steps.map((outer, i) =>
    i === branch && outer.kind === "branch" && step.kind !== "branch"
      ? { ...outer, steps: [...outer.steps, step] }
      : outer,
  );
  return { ...design, steps };
}

export const OPERATOR_LABEL: Record<Operator, string> = {
  "==": "bằng",
  "!=": "khác",
  ">": "lớn hơn",
  ">=": "từ",
  "<": "nhỏ hơn",
  "<=": "tới",
};

/** Điều kiện của nhánh rẽ viết cho người đọc, ví dụ "amount lớn hơn 100". */
export function conditionText(branch: BranchStep): string {
  const value = typeof branch.value === "boolean" ? (branch.value ? "Có" : "Không") : String(branch.value);
  return `${branch.variable} ${OPERATOR_LABEL[branch.op]} ${value}`;
}

/** "P3D" thành "3 ngày", "PT4H" thành "4 giờ"; dạng khác giữ nguyên. */
export function durationText(duration: string): string {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$/.exec(duration);
  if (!match) return duration;
  const parts = [
    [match[1], "ngày"],
    [match[2], "giờ"],
    [match[3], "phút"],
    [match[4], "giây"],
  ]
    .filter(([n]) => n)
    .map(([n, unit]) => `${n} ${unit}`);
  return parts.length > 0 ? parts.join(" ") : duration;
}
