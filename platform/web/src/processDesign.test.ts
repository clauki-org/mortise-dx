// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử các hàm sửa danh sách bước và dựng sơ đồ của trang "Thiết kế quy trình" (ADR 0102).

import { describe, expect, it } from "vitest";
import {
  append,
  durationText,
  moveAt,
  newBranch,
  newTask,
  type ProcessDesign,
  removeAt,
  replaceAt,
  stepAt,
  type TaskStep,
  usedIds,
  withDecision,
} from "./processDesign";
import { diagramOf } from "./processDiagram";

const approve: TaskStep = {
  kind: "task",
  id: "approve",
  name: "Duyệt",
  role: "manager",
  authority: false,
  four_eyes: true,
  due: "P3D",
  fields: ["comment", "approved"],
  decision: { variable: "approved", end_id: "rejected", end_name: "Từ chối" },
};
const supply: ProcessDesign = {
  name: "Đề nghị",
  seal: false,
  steps: [approve],
  end_id: "approved",
  end_name: "Đã duyệt",
};

describe("danh sách bước", () => {
  it("bước mới có mã chưa dùng và trường ý kiến", () => {
    const first = newTask(supply);
    const twice = newTask(append(supply, first));
    expect(first.id).toBe("step_1");
    expect(twice.id).toBe("step_2");
    expect(first.fields).toEqual(["comment"]);
    expect(usedIds(supply)).toEqual(new Set(["approve", "rejected", "approved"]));
  });

  it("thêm bước trước bước duyệt bằng nút lên", () => {
    const added = append(supply, { ...newTask(supply), name: "Phòng Tài chính xem xét" });
    const moved = moveAt(added, [1], -1);
    expect(moved.steps.map((step) => step.id)).toEqual(["step_1", "approve"]);
    expect(moveAt(moved, [0], -1)).toEqual(moved);
    expect(removeAt(moved, [0]).steps).toEqual([approve]);
  });

  it("nút quyết định thêm biến vào trường và bật người lập không tự duyệt; tắt thì bỏ biến", () => {
    const task = newTask(supply);
    const decided = withDecision(task, true, supply);
    expect(decided.four_eyes).toBe(true);
    expect(decided.fields).toEqual(["comment", "approved_step_1"]);
    expect(decided.decision?.end_id).toBe("returned_1");
    expect(withDecision(decided, false, supply).fields).toEqual(["comment"]);
  });

  it("sửa bước trong nhánh rẽ theo đường dẫn hai cấp", () => {
    const branched = { ...supply, steps: [newBranch(supply), approve] };
    const inner = stepAt(branched, [0, 0]);
    if (inner.kind !== "task") throw new Error("bước đầu của nhánh là bước người làm");
    const renamed = replaceAt(branched, [0, 0], { ...inner, name: "Kiểm tra thêm" });
    expect(stepAt(renamed, [0, 0])).toMatchObject({ name: "Kiểm tra thêm" });
    expect(stepAt(append(renamed, newTask(renamed), 0), [0, 1]).kind).toBe("task");
  });

  it("đọc thời hạn ISO 8601", () => {
    expect(durationText("P3D")).toBe("3 ngày");
    expect(durationText("P1DT12H")).toBe("1 ngày 12 giờ");
    expect(durationText("khác")).toBe("khác");
  });
});

describe("sơ đồ", () => {
  it("bước duyệt rẽ sang điểm trả lại, đi tiếp tới điểm kết thúc", () => {
    const { nodes, edges } = diagramOf(supply);
    expect(nodes.map((node) => node.id)).toEqual(["start-event", "approve", "decide-approve", "rejected", "approved"]);
    expect(edges.map((edge) => [edge.source, edge.target, edge.label])).toEqual([
      ["start-event", "approve", undefined],
      ["approve", "decide-approve", undefined],
      ["decide-approve", "rejected", "Trả lại"],
      ["decide-approve", "approved", "Duyệt"],
    ]);
  });

  it("nhánh rẽ: điều kiện sai thì đi thẳng tới bước sau nhánh", () => {
    const branch = newBranch(supply);
    const { edges } = diagramOf({ ...supply, steps: [branch, approve] });
    expect(edges).toContainEqual({ id: `${branch.id}->approve`, source: branch.id, target: "approve", label: "không" });
    expect(edges).toContainEqual({ id: `${branch.id}->step_1`, source: branch.id, target: "step_1", label: "đúng" });
  });
});
